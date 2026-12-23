# Oxylog

Oxylog displays readings from a monitoring device and sends email alerts.

## Language

**Monitoring device**

The Arduino Uno R3 and its connected MQ-2 sensor, considered as one source of readings.

**Host computer**

The computer connected to the monitoring device by USB. It receives readings from the Arduino.

**MQ-2 reading**

One observation of the sensor's response to smoke or flammable gases. A reading alone cannot identify a specific gas or establish its concentration.

_Avoid_ calling a reading an oxygen level or an air quality index. Reporting a concentration in parts per million (ppm) requires calibration for the gas of interest.

**Limit crossing**

A reading that reaches or exceeds the configured upper limit after readings below it.

**Spike**

A sudden rise relative to recent readings. A spike can occur even when the reading is below the upper limit.

**Alert incident**

An episode that starts when either the limit condition or the spike condition is met. Both conditions can belong to one incident, which warrants one email. A gap in readings does not end the incident.

**Delayed email**

An alert email sent after connectivity returns. It identifies the original observation time so the recipient can distinguish a past event from a new one.

**Public demo**

The version of Oxylog that uses simulated readings only. It never displays real monitoring data or sends email.
