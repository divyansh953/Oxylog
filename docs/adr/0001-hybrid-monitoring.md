# Run monitoring on the USB host and sync to free cloud services

The Arduino Uno R3 connects by USB, so the host computer receives the readings. Keep recording, alert detection and a dashboard on that computer so an internet outage does not interrupt local monitoring. Sync to an online dashboard using only free service plans, without paid overages, expiring trial credits or a purchased domain.

## Consequences

- The host must be awake and connected to the device to detect new spikes.
- Store pending updates and alerts locally across restarts. Preserve observation times when sending delayed data and prevent retries from creating duplicate incidents.
- Show when the last reading was recorded. A gap in readings cannot establish that an alert has cleared.
- Separate cloud synchronization and email delivery so a failure in one does not block the other. If a free limit is reached, report the delay and keep monitoring locally.
