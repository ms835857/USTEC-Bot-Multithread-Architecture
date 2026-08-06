const { contextBridge, ipcRenderer } = require('electron');

/**
 * Context Isolation Bridge
 * Exposes safe desktop APIs to window.electronAPI
 */
contextBridge.exposeInMainWorld('electronAPI', {
  /**
   * Hide/Minimize the main window to the system tray
   */
  minimizeToTray: () => ipcRenderer.invoke('minimize-to-tray'),

  /**
   * Restore and bring focus to the main window
   */
  showWindow: () => ipcRenderer.invoke('show-window'),

  /**
   * Explicitly exit the application and stop background processes
   */
  quitApp: () => ipcRenderer.invoke('quit-app'),

  /**
   * Trigger native OS desktop Toast Notification
   */
  showNotification: (title, body) => ipcRenderer.invoke('show-notification', { title, body })
});
