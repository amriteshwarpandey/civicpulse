"use client";

import L from "leaflet";
import { useEffect, useRef } from "react";
import { CATEGORY, STATUS } from "@/lib/model";
import type { IncidentRow } from "@/lib/types";
import { signSvg } from "./sign";

type Point = { lat: number; lon: number };
type Props = {
  incidents?: IncidentRow[];
  chosen?: string | null;
  onChoose?: (id: string) => void;
  onMove?: (bbox: string) => void;
  /** Show this area first. Later changes do not move the map. */
  start?: Point[];
  pin?: Point | null;
  onPin?: (point: Point) => void;
  circles?: (Point & { radius: number; label: string })[];
  focus?: Point | null;
  className?: string;
  label: string;
};

export default function CityMap(props: Props) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>(null);
  const layers = useRef<{ incidents: L.LayerGroup; circles: L.LayerGroup; pin?: L.Marker }>(null);
  const latest = useRef(props);
  useEffect(() => {
    latest.current = props;
  });
  const { incidents, chosen, pin, circles, focus } = props;

  useEffect(() => {
    const view = L.map(box.current!, { zoomControl: false });
    L.control.zoom({ position: "topright" }).addTo(view);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(view);
    const points = latest.current.start ?? [];
    if (points.length > 1) view.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lon])), { padding: [40, 40], maxZoom: 16 });
    else if (points[0]) view.setView([points[0].lat, points[0].lon], 16);
    else view.setView([20, 30], 2);
    map.current = view;
    layers.current = { incidents: L.layerGroup().addTo(view), circles: L.layerGroup().addTo(view) };
    const report = () => latest.current.onMove?.(view.getBounds().toBBoxString());
    view.on("moveend", report);
    view.on("click", (event) => latest.current.onPin?.({ lat: event.latlng.lat, lon: event.latlng.lng }));
    report();
    return () => {
      view.remove();
      map.current = null;
      layers.current = null;
    };
  }, []);

  useEffect(() => {
    const group = layers.current!.incidents;
    group.clearLayers();
    for (const incident of incidents ?? []) {
      const size = 30 + Math.round(incident.priority / 6); // urgent signs are larger
      L.marker([incident.lat, incident.lon], {
        icon: L.divIcon({
          html: signSvg(incident.category, incident.status, size),
          className: `sign-marker ${incident.id === chosen ? "chosen" : ""}`,
          iconSize: [size, size],
        }),
        title: `${CATEGORY[incident.category]}, ${STATUS[incident.status]}`,
        alt: `${CATEGORY[incident.category]}, ${STATUS[incident.status]}`,
        zIndexOffset: incident.id === chosen ? 1000 : incident.priority,
      })
        .on("click", () => latest.current.onChoose?.(incident.id))
        .addTo(group);
    }
  }, [incidents, chosen]);

  useEffect(() => {
    const group = layers.current!.circles;
    group.clearLayers();
    for (const circle of circles ?? [])
      L.circle([circle.lat, circle.lon], { radius: circle.radius, color: "#a8201a", weight: 2, fillOpacity: 0.15 })
        .bindTooltip(circle.label)
        .addTo(group);
  }, [circles]);

  useEffect(() => {
    const all = layers.current!;
    all.pin?.remove();
    all.pin = undefined;
    if (!pin) return;
    all.pin = L.marker([pin.lat, pin.lon], {
      draggable: true,
      alt: "The place you marked",
      icon: L.divIcon({
        className: "sign-marker",
        iconSize: [36, 48],
        iconAnchor: [18, 46],
        html: '<svg width="36" height="48" viewBox="0 0 36 48"><path d="M18 46C8 32 3 26 3 17a15 15 0 0 1 30 0c0 9-5 15-15 29z" fill="#a8201a" stroke="#fff" stroke-width="2.500"/><circle cx="18" cy="17" r="5.500" fill="#fff"/></svg>',
      }),
    })
      .on("dragend", (event) => {
        const at = (event.target as L.Marker).getLatLng();
        latest.current.onPin?.({ lat: at.lat, lon: at.lng });
      })
      .addTo(map.current!);
  }, [pin]);

  useEffect(() => {
    if (focus) map.current!.setView([focus.lat, focus.lon], Math.max(map.current!.getZoom(), 16));
  }, [focus]);

  return <div ref={box} role="region" aria-label={props.label} className={`isolate ${props.className ?? ""}`} />;
}
