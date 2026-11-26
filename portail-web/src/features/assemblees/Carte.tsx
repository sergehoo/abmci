import "leaflet/dist/leaflet.css";
import L from "leaflet";
import { useEffect, useRef } from "react";

export type Point = { id: number; nom: string; lat: number; lng: number };

const ABIDJAN: [number, number] = [5.345, -4.024];

/** Carte OpenStreetMap des assemblées. Les libellés sont insérés en texte (jamais en HTML). */
export default function Carte({ points, onSelect, hauteur = "h-80", zoom = 7 }: { points: Point[]; onSelect?: (id: number) => void; hauteur?: string; zoom?: number }) {
  const conteneur = useRef<HTMLDivElement>(null);
  const carte = useRef<L.Map | null>(null);
  const couche = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!conteneur.current) return;
    const m = L.map(conteneur.current, { scrollWheelZoom: false }).setView(ABIDJAN, zoom);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(m);
    carte.current = m;
    couche.current = L.layerGroup().addTo(m);
    return () => {
      m.remove();
      carte.current = null;
    };
  }, [zoom]);

  useEffect(() => {
    const m = carte.current;
    const groupe = couche.current;
    if (!m || !groupe) return;
    groupe.clearLayers();
    for (const p of points) {
      const etiquette = document.createElement("span");
      etiquette.textContent = p.nom;
      const marqueur = L.circleMarker([p.lat, p.lng], { radius: 8, color: "#ffffff", weight: 2, fillColor: "#4f46e5", fillOpacity: 1 })
        .bindTooltip(etiquette)
        .addTo(groupe);
      if (onSelect) marqueur.on("click", () => onSelect(p.id));
    }
    if (points.length > 1) m.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lng] as [number, number])), { padding: [24, 24], maxZoom: 13 });
    else if (points.length === 1) m.setView([points[0].lat, points[0].lng], 14);
  }, [points, onSelect]);

  return <div ref={conteneur} role="region" aria-label="Carte des assemblées" className={`${hauteur} w-full overflow-hidden rounded-(--radius-card) border border-border`} />;
}
