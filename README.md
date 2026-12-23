# Oxylog

Oxylog will show MQ-2 sensor readings on a dashboard and send email when a reading triggers an alert.

**Status** · Requirements and repository setup. There is no runnable release yet.

## Hardware connection

The Arduino sketch will read the MQ-2 analog output on A0 of an [Arduino Uno R3](https://docs.arduino.cc/hardware/uno-rev3/) and send one raw reading per second over USB to the [host computer](GLOSSARY.md).

Live monitoring depends on the host staying awake, connected by USB and running the software that reads the serial port. If the connection stops, Oxylog cannot detect new spikes from this device.

## What the sensor measures

The [MQ-2](https://www.winsen-sensor.com/product/mq-2.html) responds to smoke and several flammable gases. A change in the [sensor reading](GLOSSARY.md) alone cannot identify the gas or establish its concentration. Keep a certified alarm in place for safety. Oxylog is a monitoring prototype.

## Hybrid deployment

The [deployment decision](docs/adr/0001-hybrid-monitoring.md) sets a zero-cost limit on hosting, storage and email. The host computer runs the local dashboard and checks readings for alerts. The online dashboard shows the latest data it has received and when the device recorded it.

```mermaid
flowchart LR
    sensor[MQ-2 sensor] --> uno[Arduino Uno R3]
    subgraph host[Host computer]
        reader[USB reader] --> local[(Local history)]
        local --> dash[Local dashboard]
        local --> rules[Alert checks]
        rules --> queue[Pending email]
    end
    uno -->|USB| reader
    local -->|When online| team[Private team dashboard]
    queue -->|When online| inbox[Alert recipient]
    samples[Simulated readings] --> demo[Public demo]
```

| Situation | Local dashboard | Online dashboard and email |
| --- | --- | --- |
| USB and internet available | Display and record new readings | Sync readings and send alert emails |
| Internet unavailable | Continue recording and checking for alerts | Mark old readings as stale. Queue updates and email on the host. |
| Connection restored | Keep monitoring during catch-up | Sync missed data with its original timestamps. Identify delayed emails. |
| USB disconnected or host asleep | No new readings. Show loss of connection when the host is running. | Show the last observation time and mark stale data. New spikes cannot be detected. |
| Free allowance exhausted | Continue monitoring | Pause the affected service and show its status locally. Retry when the allowance resets. |

## Dashboard and alerts

The private dashboard is for the owner and invited team members. It will show the latest reading, a live chart, USB and sync status, alert history and CSV export. The public demo will use sample data only and cannot send email.

Either an upper limit or a sudden jump relative to recent readings can start an [alert incident](GLOSSARY.md). Both trigger values must be set for the device before real alerts are enabled. Evaluate each reading on the host before grouping readings for the cloud.

Send one email per incident to the configured recipient, even when both conditions trigger together or several readings remain elevated. If offline, keep the notification pending. Mark it as delayed when sent and include the original observation time.

## First milestone

Follow one sample reading from the module to the dashboard. Then replay a sequence with a known alert and check the message count, recipient and contents in a test inbox.

## Working on Oxylog

- Track features and bugs in [GitHub Issues](https://github.com/divyansh953/Oxylog/issues).
- Include a small, anonymized example when reporting unexpected readings or alerts.
- Use a branch for each change. Link its issue in the pull request and include the steps you used to verify it.
- Keep credentials and real recipient lists out of commits, issue reports, screenshots and logs. Use placeholders in configuration examples.
