"use client";

import { useState } from "react";

interface SupplierPhotoProps {
  src: string | null;
  alt: string;
  className?: string;
}

/**
 * A supplier-hosted image (https only; the API enforces it). A plain <img> on purpose:
 * next/image would need every supplier's host allow-listed in next.config. No referrer
 * is sent, and a broken link simply hides the image.
 */
export function SupplierPhoto({ src, alt, className = "" }: SupplierPhotoProps) {
  const [failed, setFailed] = useState(false);
  if (!src || failed || !src.startsWith("https://")) return null;

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      loading="lazy"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={`rounded-lg border border-border bg-surface-3 object-cover ${className}`}
    />
  );
}
