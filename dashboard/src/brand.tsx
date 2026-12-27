// The client's branding, from the API (GET /public/brand, set with BRAND_* in .env).
// Nothing else in the dashboard names the organisation: read it from useBrand().
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { API_URL } from "./api";

export interface Brand {
  name: string;
  logo_url: string;
  primary_colour: string;
  contact: string;
  /** False when the server has no Telegram bot token, so nothing promises Telegram alerts. */
  telegram_ready: boolean;
}

export const DEFAULT_BRAND: Brand = { name: "Flood Intelligence", logo_url: "", primary_colour: "#1f8fb3", contact: "", telegram_ready: true };

const BrandContext = createContext<Brand>(DEFAULT_BRAND);

/** Only #RRGGBB colours and https:// or same-site logo paths are used. */
export function cleanBrand(raw: Partial<Brand> | null | undefined): Brand {
  const b = raw ?? {};
  const colour = typeof b.primary_colour === "string" && /^#[0-9a-f]{6}$/i.test(b.primary_colour) ? b.primary_colour : DEFAULT_BRAND.primary_colour;
  const logo = typeof b.logo_url === "string" && (b.logo_url.startsWith("https://") || b.logo_url.startsWith("/")) ? b.logo_url : "";
  const name = typeof b.name === "string" && b.name.trim() ? b.name.trim().slice(0, 60) : DEFAULT_BRAND.name;
  const contact = typeof b.contact === "string" ? b.contact.trim().slice(0, 160) : "";
  return { name, logo_url: logo, primary_colour: colour, contact, telegram_ready: b.telegram_ready !== false };
}

export function BrandProvider({ children, initial }: { children: ReactNode; initial?: Brand }) {
  const [brand, setBrand] = useState<Brand>(initial ?? DEFAULT_BRAND);
  useEffect(() => {
    if (initial) return;
    let live = true;
    fetch(`${API_URL}/public/brand`)
      .then((r) => (r.ok ? r.json() : null))
      .then((b) => live && b && setBrand(cleanBrand(b)))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [initial]);
  useEffect(() => {
    document.documentElement.style.setProperty("--brand", brand.primary_colour);
    document.title = brand.name;
  }, [brand]);
  return <BrandContext.Provider value={brand}>{children}</BrandContext.Provider>;
}

export const useBrand = () => useContext(BrandContext);
