# AC PID Power

Een zelfstandige Home Assistant/HACS-integratie die de virtuele externe temperatuur van een inverter-airco bijstuurt op basis van het elektrische opgenomen vermogen. De integratie staat in `custom_components/ac_pid_power`.

## Eerste configuratie

Voeg **AC PID Power** toe via Instellingen → Apparaten & diensten → Integratie toevoegen. Selecteer:
- `climate.climacontrol_cc_huiskamer_climate`
- `sensor.climacontrol_cc_huiskamer_power_consumption`
- `sensor.climacontrol_cc_huiskamer_sensor_temperature`
- `sensor.climacontrol_cc_huiskamer_defrost`

Gebruik als naam **Panasonic huiskamer PID Power**. De uitgang wordt dan de entiteit `sensor.panasonic_huiskamer_pid_power_external_temperature`.

## Regellogica

- Alleen actief bij klimaatmodus `heat`; bij `off` en `cool` wordt de bestaande uitgang vastgehouden en wordt niet geleerd.
- Ontdooien pauzeert de regeling. Na defrost volgt 240 seconden stabilisatie.
- Vermogen tot en met 15 W geldt als compressor uit. Onder 339 W wordt niet geleerd of bijgestuurd; dit is de huidige waargenomen stabiele ondergrens, geen fysieke limiet.
- Het initiële basisdoel is **359 W**. Dit is een startwaarde, geen vaste vermogenslimiet: de gevraagde doelwaarde loopt op als de kamer onder de ingestelde temperatuur zit, tot maximaal het waargenomen bereik.
- Vermogen wordt gefilterd. De virtuele temperatuur verandert langzaam, maximaal 0,1 °C per regelcyclus en binnen ±3 °C correctie.
- De gevoeligheid wordt alleen geleerd uit stabiele, niet-defrost waarnemingen.

## MQTT-koppeling

Laat de bestaande automation elke vijf seconden deze sensor publiceren tijdens `heat`:
`sensor.panasonic_huiskamer_pid_power_external_temperature`

Topic:
`climacontrol/HVAC_21A7C0/sensor/external/temperature/set`

Bij `off` kun je de echte kamertemperatuur blijven publiceren zoals in de bestaande automation. De integratie publiceert zelf geen MQTT-berichten.

## Belangrijk

De 359 W is voorlopig de basisvraag rond het huidige stabiele minimum. Omdat 339 W alleen de laagste tot nu toe waargenomen stabiele waarde is, wordt die grens niet als absolute compressorgrens behandeld. Controleer de eerste tests en de diagnose-attributen voordat je de regeling langdurig autonoom laat draaien.
