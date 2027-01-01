"use client";

import dynamic from "next/dynamic";

/** Leaflet needs a browser, so the map is never drawn on the server. */
export const CityMap = dynamic(() => import("./city-map"), {
  ssr: false,
  loading: () => <div className="h-full min-h-64 bg-kerb" />,
});
