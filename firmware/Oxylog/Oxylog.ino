// Uno R3, MQ-2 analog output on A0. Emit sequence,raw ADC count at 1 Hz.
unsigned long sequenceNumber = 0;
unsigned long lastSample = 0;

void setup() {
  Serial.begin(9600);
}

void loop() {
  const unsigned long now = millis();
  if (now - lastSample >= 1000UL) {
    lastSample = now;
    Serial.print(sequenceNumber++);
    Serial.print(',');
    Serial.println(analogRead(A0));
  }
}
