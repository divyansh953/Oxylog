# Oxylog

[Try the sample dashboard](https://divyansh953.github.io/Oxylog/) · [Report an issue](https://github.com/divyansh953/Oxylog/issues) · [Terms](GLOSSARY.md)

Oxylog records raw MQ-2 readings from one Arduino Uno R3 over USB. The Windows host checks each reading for a spike or an upper limit, queues email and syncs summaries to a private Neon Postgres dashboard. The public demo runs entirely on simulated data.

**For lab use only.** The [MQ-2](https://www.winsen-sensor.com/product/mq-2.html) responds to multiple substances. Raw ADC counts cannot establish a gas concentration or a safe environment. Keep certified alarms in place.

## Start on Windows

1. Install Python 3.11 or newer with the `python` command available. Download or clone this repository. Double-click **Start Oxylog.cmd**. On first use it installs pyserial into a local environment. Keep its window open and the computer awake.
2. With power disconnected, check the pin labels and supply requirements on your module. For a compatible 5 V analog MQ-2 module, connect VCC to 5 V, GND to GND and AO to A0. Check your module's power requirements against the available supply. Connect the [Uno R3](https://docs.arduino.cc/hardware/uno-rev3/) by USB data cable.
3. Open [the local monitor](http://127.0.0.1:8765/) and choose **Device & alerts**. Automatic selection recognizes a single Uno R3. For a compatible USB adapter, select its COM port and save. Close Arduino Serial Monitor.
4. If the board already runs the Oxylog sketch, readings start automatically. Otherwise, upload [Oxylog.ino](firmware/Oxylog/Oxylog.ino) once with Arduino IDE using **Arduino Uno** and the correct port. On hosts provisioned with the local Arduino CLI and AVR tools the dashboard can upload directly. This overwrites the board program after confirmation.
5. Check for a new reading each second. Use **Export CSV** for the full local recording, including the time in UTC and a gap flag. The display uses your browser's local time. Press Ctrl+C in the launcher to stop.

## Enable alerts

- Once the sensor is warmed up and calibrated for your experiment, enter both thresholds in **Device & alerts**. Each is a whole number from 1 to 1023. Choose **Sensor ready** and save. Reconfirm readiness after restarting the host app or uploading a sketch.
- The upper limit applies immediately. The spike rule compares the current reading to the median of the previous five consecutive samples. Either condition opens one incident. The reference stays fixed during the incident. Five consecutive readings below both applicable rules resolve it. A USB gap resets the consecutive count and leaves an open incident open.
- To enable email, enter the Gmail sender, its [app password](https://support.google.com/accounts/answer/185833) and recipient locally. Select **Send pending and new alerts** and save. Windows protects the saved password with DPAPI. A saved setting does not confirm delivery. Enabling mail also processes the existing queue.
- **Pending** means waiting for delivery. **Accepted** means the SMTP server accepted the message. **Unconfirmed** means delivery may have occurred. Check the inbox before taking action. Ambiguous sends are never automatically repeated. Retries, resolved alerts and alerts prepared more than 15 seconds after observation are marked delayed.

## Operation and deployment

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


The host stores raw readings and pending work in `monitor.sqlite3`. Keep this file to preserve history and avoid replaying old data under a new identity. Monitor free disk space. Local recording has no automatic expiry. The chart covers up to 15 minutes and history lists the latest 200 incidents.

[Private dashboard setup](cloud/README.md) describes deploying the optional Neon function and provisioning a host. A fresh clone runs locally without credentials. The [deployment decision](docs/adr/0001-hybrid-monitoring.md) explains offline operation. GitHub Actions publishes only the six static sample files from `web/` after checks on main.

## Verification

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
npm ci --prefix cloud
node cloud/check.mjs
node cloud/build.mjs
arduino-cli compile --fqbn arduino:avr:uno firmware/Oxylog
```

The device credential test uses Windows. For browser checks install Chrome and `python -m pip install playwright`, then run `python tests/browser_smoke.py`. Add `--team` on a provisioned machine to check private sign-in. Add `--public` to check the deployed demo. The smoke test uses a disposable database, simulated input and no real recipient.

## Working on Oxylog

- Track features and bugs in [GitHub Issues](https://github.com/divyansh953/Oxylog/issues).
- Include a small, anonymized example when reporting unexpected readings or alerts.
- Use a branch for each change. Link its issue in the pull request and include the steps you used to verify it.
- Keep credentials and real recipient lists out of commits, issue reports, screenshots and logs. Use placeholders in configuration examples.
