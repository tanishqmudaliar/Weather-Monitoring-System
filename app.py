import os
from datetime import datetime

import requests
from dotenv import load_dotenv
from flask import Flask, request, jsonify, render_template, send_from_directory, current_app

from deploy import register_deployment
from log_viewer import register_logs

load_dotenv()
app = Flask(__name__)
API_KEY = os.getenv("OPENWEATHER_API_KEY")
BASE_URL = "https://api.openweathermap.org/data/2.5"
register_deployment(app)
register_logs(app)


@app.route('/')
def home():
    return render_template('index.html', asset_version=current_app.config["ASSET_VERSION"]), {
        "Cache-Control": "no-cache"
    }


@app.route('/favicon.ico')
def favicon():
    """Serve favicon"""
    return send_from_directory(app.static_folder, 'favicon.ico')


@app.route('/api/reverse-geocode')
def reverse_geocode():
    """Get city name from coordinates"""
    lat = request.args.get("lat")
    lon = request.args.get("lon")

    if not (lat and lon):
        return jsonify({"error": "Missing coordinates"}), 400
    if not API_KEY:
        return jsonify({"error": "Server misconfigured"}), 500

    url = f"https://api.openweathermap.org/geo/1.0/reverse?lat={lat}&lon={lon}&limit=1&appid={API_KEY}"

    try:
        r = requests.get(url, timeout=5)
        if not r.ok:
            return jsonify({"error": "Geocoding failed"}), r.status_code

        arr = r.json()
        if not arr:
            return jsonify({"error": "No results"}), 404

        city = arr[0].get("name")
        return jsonify({"city": city, "raw": arr[0]})
    except requests.RequestException:
        return jsonify({"error": "Service unavailable"}), 502


@app.route('/api/current-weather')
def get_current_weather():
    """Fetch current weather data"""
    location = request.args.get('location', '')
    if not location:
        return jsonify({"error": "Location required"}), 400

    url = f"{BASE_URL}/weather?q={location}&appid={API_KEY}&units=metric"

    try:
        response = requests.get(url, timeout=10)
        if response.status_code != 200:
            return jsonify({"error": "Weather data unavailable"}), response.status_code

        data = response.json()

        # OpenWeatherMap doesn't include UV, so pull it from a second,
        # free API using the coordinates we already have
        lat = data['coord']['lat']
        lon = data['coord']['lon']
        uv_index = get_uv_index_from_open_meteo(lat, lon)

        weather_data = {
            "location": f"{data['name']}, {data.get('sys', {}).get('country', '')}",
            "temperature": data['main']['temp'],
            "feels_like": data['main']['feels_like'],
            "temp_min": data['main']['temp_min'],
            "temp_max": data['main']['temp_max'],
            "description": data['weather'][0]['description'].title(),
            "icon": data['weather'][0]['icon'],
            "weather_id": data['weather'][0]['id'],
            "weather_main": data['weather'][0]['main'],
            "humidity": data['main']['humidity'],
            "pressure": data['main']['pressure'],
            "pressure_sea_level": data['main'].get('sea_level', data['main']['pressure']),
            "pressure_grnd_level": data['main'].get('grnd_level', data['main']['pressure']),
            "wind_speed": data['wind']['speed'],
            "wind_direction": data['wind'].get('deg', 0),
            "wind_gust": data['wind'].get('gust', data['wind']['speed']),
            "clouds": data.get('clouds', {}).get('all', 0),
            "visibility": data.get('visibility', 10000),
            "timestamp": data['dt'],
            "sunrise": data['sys']['sunrise'],
            "sunset": data['sys']['sunset'],
            "timezone": data.get('timezone', 0),
            "uv_index": uv_index,
            "rain_1h": data.get('rain', {}).get('1h', 0),
            "snow_1h": data.get('snow', {}).get('1h', 0)
        }

        return jsonify(weather_data)
    except requests.RequestException:
        return jsonify({"error": "Service unavailable"}), 502
    except Exception as e:
        app.logger.exception("Weather request failed")
        return jsonify({"error": "Unable to retrieve weather data"}), 500


@app.route('/api/forecast')
def get_forecast():
    """Fetch 5-day forecast"""
    location = request.args.get('location', '')
    if not location:
        return jsonify({"error": "Location required"}), 400

    # Geocode first since the forecast endpoint needs lat/lon, not a name
    geo_url = f"https://api.openweathermap.org/geo/1.0/direct?q={location}&limit=1&appid={API_KEY}"

    try:
        geo_response = requests.get(geo_url, timeout=10)
        if geo_response.status_code != 200 or not geo_response.json():
            return jsonify({"error": "Location not found"}), 400

        coords = geo_response.json()[0]
        lat, lon = coords['lat'], coords['lon']

        # Get forecast
        forecast_url = f"{BASE_URL}/forecast?lat={lat}&lon={lon}&appid={API_KEY}&units=metric"
        response = requests.get(forecast_url, timeout=10)

        if response.status_code != 200:
            return jsonify({"error": "Forecast unavailable"}), response.status_code

        data = response.json()

        processed_forecast = []
        for item in data['list']:
            processed_forecast.append({
                "dt": item['dt'],
                "date": datetime.fromtimestamp(item['dt']).strftime('%Y-%m-%d %H:%M:%S'),
                "temp": item['main']['temp'],
                "feels_like": item['main']['feels_like'],
                "temp_min": item['main']['temp_min'],
                "temp_max": item['main']['temp_max'],
                "description": item['weather'][0]['description'].title(),
                "icon": item['weather'][0]['icon'],
                "humidity": item['main']['humidity'],
                "pressure": item['main']['pressure'],
                "wind_speed": item['wind']['speed'],
                "wind_direction": item['wind'].get('deg', 0),
                "clouds": item['clouds']['all'],
                "pop": item.get('pop', 0) * 100,
                "rain_3h": item.get('rain', {}).get('3h', 0),
                "snow_3h": item.get('snow', {}).get('3h', 0)
            })

        return jsonify(processed_forecast)
    except requests.RequestException:
        return jsonify({"error": "Service unavailable"}), 502
    except Exception as e:
        app.logger.exception("Forecast request failed")
        return jsonify({"error": "Unable to retrieve forecast data"}), 500


@app.route('/api/air-quality')
def get_air_quality():
    """Fetch air quality data"""
    location = request.args.get('location', '')
    if not location:
        return jsonify({"error": "Location required"}), 400

    # Get coordinates
    geo_url = f"https://api.openweathermap.org/geo/1.0/direct?q={location}&limit=1&appid={API_KEY}"

    try:
        geo_response = requests.get(geo_url, timeout=10)
        if geo_response.status_code != 200 or not geo_response.json():
            return jsonify({"error": "Location not found"}), 400

        coords = geo_response.json()[0]
        lat, lon = coords['lat'], coords['lon']

        # Get air quality
        aqi_url = f"http://api.openweathermap.org/data/2.5/air_pollution?lat={lat}&lon={lon}&appid={API_KEY}"
        response = requests.get(aqi_url, timeout=10)

        if response.status_code != 200:
            return jsonify({"error": "Air quality data unavailable"}), response.status_code

        data = response.json()

        if 'list' in data and len(data['list']) > 0:
            aqi_data = data['list'][0]
            components = aqi_data.get('components', {})

            # Prefer converting PM2.5 to the US EPA scale; fall back to
            # OWM's own 1-5 index (scaled) if PM2.5 isn't available
            pm25 = components.get('pm2_5', 0)
            us_aqi = calculate_us_aqi_from_pm25(pm25) if pm25 > 0 else aqi_data['main']['aqi'] * 50

            return jsonify({
                "aqi": round(us_aqi),
                "pm25": components.get('pm2_5', 0),
                "pm10": components.get('pm10', 0),
                "o3": components.get('o3', 0),
                "no2": components.get('no2', 0),
                "no": components.get('no', 0),
                "so2": components.get('so2', 0),
                "co": components.get('co', 0),
                "nh3": components.get('nh3', 0)
            })
        else:
            return jsonify({"error": "No air quality data"}), 404

    except requests.RequestException:
        return jsonify({"error": "Service unavailable"}), 502
    except Exception as e:
        app.logger.exception("Air quality request failed")
        return jsonify({"error": "Unable to retrieve air quality data"}), 500


def calculate_us_aqi_from_pm25(pm25):
    """Convert PM2.5 to US EPA AQI scale"""
    # Each tuple is (conc_low, conc_high, aqi_low, aqi_high) for one
    # EPA breakpoint band; we linearly interpolate within the matching band
    breakpoints = [
        (0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 500.4, 301, 500)
    ]

    for low_c, high_c, low_i, high_i in breakpoints:
        if low_c <= pm25 <= high_c:
            aqi = ((high_i - low_i) / (high_c - low_c)) * (pm25 - low_c) + low_i
            return round(aqi)

    return 500


def get_uv_index_from_open_meteo(lat, lon):
    """Fetch UV index from Open-Meteo API"""
    try:
        url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=uv_index&timezone=auto"
        response = requests.get(url, timeout=5)

        if response.status_code == 200:
            data = response.json()
            uv_value = data.get('current', {}).get('uv_index', 0)
            return round(uv_value, 1)
        else:
            return 0
    except Exception as e:
        print(f"UV Index fetch error: {e}")
        return 0


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
