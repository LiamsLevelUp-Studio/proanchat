const { contextBridge, ipcRenderer } = require('electron');

let version = '1.0.2';
try {
  version = require('./package.json').version || version;
} catch (_) {}

const actionListeners = new Set();

ipcRenderer.on('proanchat:action', (_event, payload) => {
  actionListeners.forEach((cb) => {
    try { cb(payload); } catch (_) {}
  });
});

ipcRenderer.on('proanchat:updater', (_event, payload) => {
  if (typeof window !== 'undefined' && typeof window.__handleDesktopUpdater === 'function') {
    window.__handleDesktopUpdater(payload);
  }
});

contextBridge.exposeInMainWorld('proanchatDesktop', {
  version,
  platform: process.platform,
  setBadgeCount: (count) => ipcRenderer.send('proanchat:badge', Number(count) || 0),
  setMinimizeToTray: (enabled) => ipcRenderer.send('proanchat:tray-pref', Boolean(enabled)),
  updateVoiceState: (state) => ipcRenderer.send('proanchat:voice-state', state || {}),
  registerHotkeys: (cfg) => ipcRenderer.send('proanchat:hotkeys', cfg || {}),
  focusWindow: () => ipcRenderer.send('proanchat:focus'),
  onAction: (cb) => {
    if (typeof cb !== 'function') return () => {};
    actionListeners.add(cb);
    return () => actionListeners.delete(cb);
  }
});
