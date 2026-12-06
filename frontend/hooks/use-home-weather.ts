"use client";
import { useEffect, useState } from "react";
type WeatherSnapshot = {
  location: string;
  temperature: number;
  humidity: number;
  uv: number;
  rain: number;
  icon: string;
  condition: string;
  advice: string;
};
export function useHomeWeather() {
  const [weather, setWeather] = useState<WeatherSnapshot | null>(null);
  const [weatherError, setWeatherError] = useState<string | null>(null);
  const [weatherRequestKey, setWeatherRequestKey] = useState(1);
  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();

    async function loadWeather() {
      try {
        const query = new URLSearchParams({
          latitude: "25.0330",
          longitude: "121.5654",
          location: "臺北市",
        });
        const response = await fetch(`/api/weather?${query}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("WEATHER_UNAVAILABLE");

        const nextWeather = (await response.json()) as WeatherSnapshot;
        if (!cancelled) {
          setWeather(nextWeather);
          setWeatherError(null);
        }
      } catch (error) {
        if (!cancelled) {
          setWeather(null);
          setWeatherError("目前無法取得臺北市天氣");
        }
      }
    }

    void loadWeather();
    const intervalId = window.setInterval(loadWeather, 60 * 60 * 1000);

    return () => {
      cancelled = true;
      controller.abort();
      window.clearInterval(intervalId);
    };
  }, [weatherRequestKey]);
  return {
    weather,
    weatherError,
    refreshWeather: () => setWeatherRequestKey((key) => key + 1),
  };
}
