import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { Skeleton } from "@/components/ui/primitives";

/** QR code rendu localement (SVG), sans service tiers. */
export function Qr({ contenu, label, className = "size-44" }: { contenu: string; label: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let actif = true;
    QRCode.toString(contenu, { type: "svg", margin: 1, errorCorrectionLevel: "M" }).then((svg) => {
      if (actif) setSrc(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`);
    });
    return () => {
      actif = false;
    };
  }, [contenu]);
  return src ? <img src={src} alt={label} className={`${className} rounded-lg bg-white p-2`} /> : <Skeleton className={className} />;
}
