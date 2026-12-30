# AC PID Power

Een zelfstandige Home Assistant/HACS-integratie die een virtuele externe temperatuur voor een inverter-airco berekent. De integratie staat in `custom_components/ac_pid_power`.

## Eerste configuratie

Voeg **AC PID Power** toe via Instellingen → Apparaten & diensten → Integratie toevoegen. Selecteer:
- `climate.climacontrol_cc_huiskamer_climate`
- `sensor.climacontrol_cc_huiskamer_power_consumption`
- `sensor.climacontrol_cc_huiskamer_sensor_temperature`
- `sensor.climacontrol_cc_huiskamer_defrost`

Gebruik als naam **Panasonic huiskamer PID Power**. De uitgang wordt dan de entiteit `sensor.panasonic_huiskamer_pid_power_external_temperature`.

## Huidige veilige regelstrategie

- Alleen actief bij klimaatmodus `heat`; bij `off` en `cool` wordt de bestaande uitgang vastgehouden.
- Ontdooien pauzeert de regeling. Na defrost volgt de ingestelde stabilisatietijd (standaard 240 seconden).
- De virtuele externe temperatuur wordt berekend vanuit de gemeten kamertemperatuur en het verschil tussen setpoint en kamertemperatuur. Hij wordt dus niet meer rechtstreeks op de setpoint gebaseerd.
- De correctie is begrensd door **Maximum temperature correction** en de uitgang verandert maximaal 0,1 °C per 30 seconden.
- Vermogen tot en met de ingestelde standby-drempel (standaard 15 W) wordt als compressor-standby gezien.
- De ingestelde minimum stabiele vermogenswaarde (standaard 339 W) wordt met een tolerantie van 40 W behandeld. Daardoor blijft lage modulatie rond 339 W geldig, ook als metingen iets onder 339 W uitkomen.
- Vermogenswaarden tijdens opstart/overgang worden als `power_transition` aangeduid. De regeling leert niet van korte pieken of compressorcycli.
- Het basisdoelvermogen en maximumdoelvermogen blijven zichtbaar als configuratie/diagnostiek, maar worden in deze veilige regelstrategie niet gebruikt om de temperatuurcorrectie te sturen. Vermogen wordt gebruikt om standby, overgang en stabiele lage modulatie te herkennen.

## MQTT-koppeling

Laat de bestaande automation elke vijf seconden deze sensor publiceren tijdens `heat`:
`sensor.panasonic_huiskamer_pid_power_external_temperature`

Topic:
`climacontrol/HVAC_21A7C0/sensor/external/temperature/set`

Bij `off` kun je de echte kamertemperatuur blijven publiceren zoals in de bestaande automation. De integratie publiceert zelf geen MQTT-berichten.

## Testadvies

Houd de MQTT-automation uitgeschakeld totdat de nieuwe versie is geïnstalleerd en de uitgang in Home Assistant is gecontroleerd. Test daarna eerst met een kleine setpoint-afwijking en blijf de kamertemperatuur, uitgangstemperatuur, opgenomen vermogen en status volgen. Dit is een voorzichtige regelstrategie; controleer de werkelijke reactie van de airco voordat je hem onbeheerd gebruikt.
