// Permaweld AI - GeM Portal Extension Background Service Worker

chrome.runtime.onInstalled.addListener(() => {
  console.log("[Permaweld GeM Extension] Installed successfully.");

  // Schedule a daily reminder alarm (every 24 hours = 1440 minutes)
  chrome.alarms.create("dailyGeMCheck", {
    delayInMinutes: 60,
    periodInMinutes: 1440
  });
});

// Alarm Listener for Morning Notification
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "dailyGeMCheck") {
    chrome.notifications.create({
      type: "basic",
      iconUrl: "popup.html",
      title: "Permaweld AI - Tender Scan Reminder",
      message: "Please open GeM Portal (bidplus.gem.gov.in) to scan today's new refinery and MRO tenders.",
      priority: 2
    });
  }
});
