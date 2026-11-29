const { app, BrowserWindow, Menu, Tray, desktopCapturer, session, shell, dialog, globalShortcut, ipcMain, nativeImage } = require('electron');
const path = require('path');
const fs = require('fs');
const zlib = require('zlib');

let autoUpdater = null;
try {
  ({ autoUpdater } = require('electron-updater'));
} catch (_) {}

const APP_URL = 'https://proanchat.com/';
let ICON_PATH = path.join(__dirname, 'icon.png');
if (!fs.existsSync(ICON_PATH) && fs.existsSync(path.join(__dirname, 'build', 'icon.png'))) {
  ICON_PATH = path.join(__dirname, 'build', 'icon.png');
}

let mainWindow = null;
let tray = null;
let isQuitting = false;
let minimizeToTray = true;
let voiceState = { connected: false, muted: false, deaf: false, label: '' };
let lastUnreadCount = 0;

if (!app.requestSingleInstanceLock()) {
  app.quit();
}

// Keep Supabase Realtime WebSockets & timers running at full speed when unfocused, minimized, or behind other windows
app.commandLine.appendSwitch('disable-renderer-backgrounding');
app.commandLine.appendSwitch('disable-background-timer-throttling');
app.commandLine.appendSwitch('disable-backgrounding-occluded-windows');
app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion');

function showMainWindow() {
  if (!mainWindow) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

function sendAction(action, data = {}) {
  if (!mainWindow || mainWindow.isDestroyed()) return;
  try {
    mainWindow.webContents.send('proanchat:action', { action, ...data });
  } catch (_) {}
}

// Pure-JS 3x5 bitmap font & RGBA PNG generator for crisp Windows taskbar unread badge overlay
const DIGIT_FONT = {
  '0': [0b111, 0b101, 0b101, 0b101, 0b111],
  '1': [0b010, 0b110, 0b010, 0b010, 0b111],
  '2': [0b111, 0b001, 0b111, 0b100, 0b111],
  '3': [0b111, 0b001, 0b111, 0b001, 0b111],
  '4': [0b101, 0b101, 0b111, 0b001, 0b001],
  '5': [0b111, 0b100, 0b111, 0b001, 0b111],
  '6': [0b111, 0b100, 0b111, 0b101, 0b111],
  '7': [0b111, 0b001, 0b001, 0b010, 0b010],
  '8': [0b111, 0b101, 0b111, 0b101, 0b111],
  '9': [0b111, 0b101, 0b111, 0b001, 0b111],
  '+': [0b000, 0b010, 0b111, 0b010, 0b000]
};

const CRC_TABLE = (() => {
  const t = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) c = (c & 1) ? (0xedb88320 ^ (c >>> 1)) : (c >>> 1);
    t[i] = c >>> 0;
  }
  return t;
})();

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const t = Buffer.from(type, 'ascii');
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
  return Buffer.concat([len, t, data, crc]);
}

function buildBadgeOverlayImage(count) {
  const size = 32;
  const raw = Buffer.alloc((size * 4 + 1) * size);
  const cx = 15.5, cy = 15.5, r = 14.5;
  for (let y = 0; y < size; y++) {
    const rowOff = y * (size * 4 + 1);
    raw[rowOff] = 0;
    for (let x = 0; x < size; x++) {
      const dist = Math.hypot(x - cx, y - cy);
      if (dist <= r) {
        const px = rowOff + 1 + x * 4;
        if (dist > r - 1.8) {
          raw[px] = 18; raw[px + 1] = 18; raw[px + 2] = 22; raw[px + 3] = 255;
        } else {
          raw[px] = 242; raw[px + 1] = 63; raw[px + 2] = 67; raw[px + 3] = 255;
        }
      }
    }
  }
  const text = count > 99 ? '99+' : String(count);
  const chars = [...text];
  const scale = chars.length >= 3 ? 2 : 3;
  const cw = 3 * scale;
  const gap = chars.length >= 3 ? 2 : 3;
  const totalW = chars.length * cw + (chars.length - 1) * gap;
  const totalH = 5 * scale;
  const startX = Math.round((size - totalW) / 2);
  const startY = Math.round((size - totalH) / 2);
  chars.forEach((ch, ci) => {
    const glyph = DIGIT_FONT[ch];
    if (!glyph) return;
    const gx = startX + ci * (cw + gap);
    for (let row = 0; row < 5; row++) {
      for (let col = 0; col < 3; col++) {
        if (!((glyph[row] >> (2 - col)) & 1)) continue;
        for (let sy = 0; sy < scale; sy++) {
          for (let sx = 0; sx < scale; sx++) {
            const x = gx + col * scale + sx;
            const y = startY + row * scale + sy;
            if (x >= 0 && x < size && y >= 0 && y < size) {
              const px = y * (size * 4 + 1) + 1 + x * 4;
              raw[px] = 255; raw[px + 1] = 255; raw[px + 2] = 255; raw[px + 3] = 255;
            }
          }
        }
      }
    }
  });
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 6; // RGBA
  const png = Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    pngChunk('IHDR', ihdr),
    pngChunk('IDAT', zlib.deflateSync(raw)),
    pngChunk('IEND', Buffer.alloc(0))
  ]);
  return nativeImage.createFromBuffer(png);
}

function updateUnreadOverlay(count) {
  lastUnreadCount = Math.max(0, Number(count) || 0);
  if (tray) {
    tray.setToolTip(lastUnreadCount > 0 ? `Proanchat (${lastUnreadCount} unread)` : 'Proanchat');
  }
  if (!mainWindow || mainWindow.isDestroyed()) return;
  if (typeof mainWindow.setOverlayIcon === 'function') {
    if (lastUnreadCount > 0) {
      const img = buildBadgeOverlayImage(lastUnreadCount);
      mainWindow.setOverlayIcon(img, `${lastUnreadCount} unread notifications`);
    } else {
      mainWindow.setOverlayIcon(null, '');
    }
  }
  if (process.platform === 'darwin' && app.dock) {
    app.dock.setBadge(lastUnreadCount > 0 ? (lastUnreadCount > 99 ? '99+' : String(lastUnreadCount)) : '');
  }
}

function setupMediaPermissions() {
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback) => {
    const allowed = ['media', 'mediaKeySystem', 'display-capture', 'notifications', 'fullscreen', 'clipboard-read', 'clipboard-sanitized-write'];
    callback(allowed.includes(permission));
  });

  if (typeof session.defaultSession.setDisplayMediaRequestHandler === 'function') {
    session.defaultSession.setDisplayMediaRequestHandler(async (_request, callback) => {
      try {
        const sources = await desktopCapturer.getSources({ types: ['screen', 'window'] });
        callback({ video: sources[0], audio: 'loopback' });
      } catch (_) {
        callback({});
      }
    });
  }
}

function rebuildTrayMenu() {
  if (!tray) return;
  const tpl = [
    { label: 'Open Proanchat', click: showMainWindow }
  ];
  if (voiceState.connected) {
    tpl.push({ type: 'separator' });
    tpl.push({ label: `🔊 ${voiceState.label || 'Voice Connected'}`, enabled: false });
    tpl.push({
      label: voiceState.muted ? '✓ Muted (Click to Unmute)' : 'Mute Microphone',
      click: () => sendAction('toggle-mute')
    });
    tpl.push({
      label: voiceState.deaf ? '✓ Deafened (Click to Undeafen)' : 'Deafen Audio',
      click: () => sendAction('toggle-deafen')
    });
    tpl.push({
      label: 'Disconnect Voice',
      click: () => sendAction('disconnect-voice')
    });
  }
  tpl.push({ type: 'separator' });
  tpl.push({
    label: 'Quick Switcher (Ctrl+K)',
    click: () => {
      showMainWindow();
      sendAction('quick-switcher');
    }
  });
  tpl.push({ type: 'separator' });
  tpl.push({
    label: 'Quit Proanchat',
    click: () => {
      isQuitting = true;
      app.quit();
    }
  });
  tray.setContextMenu(Menu.buildFromTemplate(tpl));
}

function createTray() {
  if (tray) return;
  try {
    tray = new Tray(ICON_PATH);
    tray.setToolTip('Proanchat');
    rebuildTrayMenu();
    tray.on('click', showMainWindow);
    tray.on('double-click', showMainWindow);
  } catch (_) {}
}

function registerDesktopHotkeys(cfg) {
  try {
    globalShortcut.unregisterAll();
  } catch (_) {}
  if (!cfg || typeof cfg !== 'object') return;
  const bind = (accel, fn) => {
    const a = String(accel || '').trim();
    if (!a) return;
    try {
      globalShortcut.register(a, fn);
    } catch (_) {}
  };
  if (cfg.mute) bind(cfg.mute, () => sendAction('toggle-mute'));
  if (cfg.deafen) bind(cfg.deafen, () => sendAction('toggle-deafen'));
  if (cfg.quickSwitcher) bind(cfg.quickSwitcher, () => {
    showMainWindow();
    sendAction('quick-switcher');
  });
}

function setupIpc() {
  ipcMain.on('proanchat:badge', (_e, count) => {
    updateUnreadOverlay(count);
  });
  ipcMain.on('proanchat:tray-pref', (_e, enabled) => {
    minimizeToTray = Boolean(enabled);
  });
  ipcMain.on('proanchat:voice-state', (_e, state) => {
    voiceState = {
      connected: Boolean(state?.connected),
      muted: Boolean(state?.muted),
      deaf: Boolean(state?.deaf),
      label: String(state?.label || '')
    };
    rebuildTrayMenu();
  });
  ipcMain.on('proanchat:hotkeys', (_e, cfg) => {
    registerDesktopHotkeys(cfg);
  });
  ipcMain.on('proanchat:focus', () => {
    showMainWindow();
  });
}

function createWindow() {
  Menu.setApplicationMenu(null);

  mainWindow = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 940,
    minHeight: 600,
    backgroundColor: '#08080a',
    icon: ICON_PATH,
    title: 'Proanchat',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      backgroundThrottling: false
    }
  });

  const baseUa = mainWindow.webContents.getUserAgent();
  mainWindow.webContents.setUserAgent(`${baseUa} ProanchatDesktop/${app.getVersion()}`);

  mainWindow.loadURL(APP_URL);

  mainWindow.webContents.on('will-navigate', (event, url) => {
    if (url.includes('action=restart_update')) {
      event.preventDefault();
      if (autoUpdater) {
        isQuitting = true;
        autoUpdater.quitAndInstall(false, true);
      }
    }
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(APP_URL)) return { action: 'allow' };
    if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    return { action: 'deny' };
  });

  mainWindow.webContents.on('before-input-event', (event, input) => {
    if (input.type === 'keyDown') {
      if (input.key === 'F11') {
        const isFs = mainWindow.isFullScreen();
        mainWindow.setFullScreen(!isFs);
        event.preventDefault();
      } else if (input.key === 'F5' || (input.control && input.key.toLowerCase() === 'r')) {
        mainWindow.webContents.reloadIgnoringCache();
        event.preventDefault();
      } else if (input.control && input.shift && input.key.toLowerCase() === 'i') {
        mainWindow.webContents.toggleDevTools();
        event.preventDefault();
      }
    }
  });

  mainWindow.on('close', (event) => {
    if (!isQuitting && tray && minimizeToTray) {
      event.preventDefault();
      mainWindow.hide();
    }
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

function notifyRendererUpdater(data) {
  if (!mainWindow || !mainWindow.webContents) return;
  try {
    mainWindow.webContents.send('proanchat:updater', data);
  } catch (_) {}
  mainWindow.webContents.executeJavaScript(`
    if (typeof window.__handleDesktopUpdater === 'function') {
      window.__handleDesktopUpdater(${JSON.stringify(data)});
    }
  `).catch(() => {});
}

function initAutoUpdater() {
  if (!app.isPackaged || !autoUpdater) return;
  try {
    autoUpdater.autoDownload = true;
    autoUpdater.autoInstallOnAppQuit = false;

    autoUpdater.on('checking-for-update', () => {
      notifyRendererUpdater({ status: 'checking' });
    });

    autoUpdater.on('update-available', (info) => {
      notifyRendererUpdater({ status: 'available', version: info.version });
    });

    autoUpdater.on('download-progress', (progressObj) => {
      notifyRendererUpdater({ status: 'downloading', percent: Math.round(progressObj.percent) });
    });

    autoUpdater.on('update-downloaded', (info) => {
      notifyRendererUpdater({ status: 'ready', version: info.version });
      if (mainWindow) {
        dialog.showMessageBox(mainWindow, {
          type: 'info',
          title: 'Update Ready — Proanchat',
          message: `Proanchat v${info.version} has finished downloading!`,
          detail: 'Would you like to restart Proanchat now to apply the update automatically?',
          buttons: ['Restart and Update Now', 'Later'],
          defaultId: 0
        }).then(({ response }) => {
          if (response === 0) {
            isQuitting = true;
            autoUpdater.quitAndInstall(false, true);
          }
        }).catch(() => {});
      }
    });

    autoUpdater.on('error', () => {});

    autoUpdater.checkForUpdatesAndNotify().catch(() => {});
    setInterval(() => {
      autoUpdater.checkForUpdatesAndNotify().catch(() => {});
    }, 2 * 60 * 60 * 1000);
  } catch (_) {}
}

app.on('second-instance', showMainWindow);

app.whenReady().then(() => {
  app.setAppUserModelId('com.proanchat.desktop');
  setupMediaPermissions();
  setupIpc();
  createTray();
  createWindow();
  initAutoUpdater();
});

app.on('before-quit', () => {
  isQuitting = true;
});

app.on('will-quit', () => {
  try { globalShortcut.unregisterAll(); } catch (_) {}
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' && (isQuitting || !minimizeToTray)) {
    app.quit();
  }
});

app.on('activate', () => {
  if (!mainWindow) createWindow();
  else showMainWindow();
});
