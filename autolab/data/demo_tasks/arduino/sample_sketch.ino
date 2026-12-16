// Sample student Arduino sketch with intentional, typical faults:
//  - long blocking delay() in loop()
//  - LED pin used without pinMode()
//  - float equality comparison
const int sensorPin = A0;

void setup() {
  Serial.begin(9600);
  pinMode(sensorPin, INPUT);
  // fault: LED_PIN never gets a pinMode()
}

void loop() {
  float voltage = analogRead(sensorPin) * (5.0 / 1023.0);
  // fault: blocking delay - the board cannot react for 600 ms
  delay(600);
  if (voltage == 2.5) {  // fault: float equality almost never true
    digitalWrite(9, HIGH);  // fault: pin 9 has no pinMode()
  } else {
    digitalWrite(9, LOW);
  }
  Serial.println(voltage);
}
