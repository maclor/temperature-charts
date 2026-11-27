# Temperature Charts

Aplikacja do zbierania i prezentowania danych z domowych czujników Zigbee.

Projekt składa się z:

- **Zigbee2MQTT** – komunikacja z SONOFF Zigbee 3.0 USB Dongle Plus V2,
- **Mosquitto** – broker MQTT,
- **Temperature Charts** – aplikacja webowa zapisująca temperaturę, wilgotność i baterię do SQLite.

## Wymagania

- Linux/DietPi x86_64,
- Docker,
- Docker Compose,
- SONOFF Zigbee 3.0 USB Dongle Plus V2 podłączony do serwera.

## Uruchomienie

1. Skopiuj repozytorium na serwer.
2. Upewnij się, że dongle jest widoczny pod stabilną ścieżką:

   ```bash
   ls -l /dev/serial/by-id/
   ```

   Obecnie konfiguracja używa:

   ```text
   /dev/serial/by-id/usb-Itead_Sonoff_Zigbee_3.0_USB_Dongle_Plus_V2_c46c9cd70491f0119340736236f0e4ad-if00-port0
   ```

3. Uruchom usługi:

   ```bash
   docker compose up -d --build
   ```

4. Sprawdź logi:

   ```bash
   docker compose logs -f zigbee2mqtt
   ```

5. Otwórz w sieci domowej:

   - aplikacja: `http://IP_SERWERA:8075`
   - panel Zigbee2MQTT: `http://IP_SERWERA:8080`

Na tym etapie nie resetuj jeszcze czujników sparowanych ze SmartLife. Czujnik Zigbee może należeć tylko do jednej sieci Zigbee; migrację do Zigbee2MQTT wykonamy po potwierdzeniu, że koordynator działa.

## Dane aplikacji

Dane SQLite są przechowywane w katalogu `app-data/`, który nie jest wersjonowany. Aktualizacja obrazu nie usuwa bazy.

Prosty backup:

```bash
docker compose stop
tar -czf temperature-charts-backup-$(date +%F).tar.gz app-data zigbee2mqtt-data
docker compose start
```

## Publikowanie obrazu do GHCR

Workflow `.github/workflows/docker.yml` publikuje obraz:

```text
ghcr.io/maclor/temperature-charts:latest
```

Po skonfigurowaniu dostępu do prywatnego obrazu na serwerze można aktualizować samą aplikację:

```bash
docker compose pull app
docker compose up -d app
```

Domyślnie pakiet GHCR może wymagać zalogowania:

```bash
echo "$GITHUB_TOKEN" | docker login ghcr.io -u maclor --password-stdin
```
