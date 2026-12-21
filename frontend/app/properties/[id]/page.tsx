import type { Metadata } from "next";
import { headers } from "next/headers";
import PropertyDetailClient from "./PropertyDetailClient";

const API = process.env.API_INTERNAL_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type PropertyPreview = {
  title: string;
  description: string;
  image_url: string | null;
  city: string;
  state: string;
  price: number;
};

async function getProperty(id: string): Promise<PropertyPreview | null> {
  try {
    const response = await fetch(`${API}/api/properties/${encodeURIComponent(id)}`, { cache: "no-store" });
    if (!response.ok) return null;
    return await response.json();
  } catch (error) {
    console.error("Could not load property sharing metadata.", error);
    return null;
  }
}

function getSiteOrigin(): URL {
  const configuredOrigin = process.env.NEXT_PUBLIC_SITE_URL;
  if (configuredOrigin) return new URL(configuredOrigin);
  const requestHeaders = headers();
  const host = requestHeaders.get("x-forwarded-host") || requestHeaders.get("host") || "localhost:3000";
  const protocol = requestHeaders.get("x-forwarded-proto") || "http";
  return new URL(`${protocol}://${host}`);
}

export async function generateMetadata({ params }: { params: { id: string } }): Promise<Metadata> {
  const [property, origin] = await Promise.all([getProperty(params.id), Promise.resolve(getSiteOrigin())]);
  const title = property ? `${property.title} | COREWEB PROPULSE` : "Property listing | COREWEB PROPULSE";
  const description = property
    ? `${property.description.slice(0, 130)} · ${property.city}, ${property.state} · ₦${Number(property.price).toLocaleString("en-NG")}`
    : "View this property listing on COREWEB PROPULSE.";
  const url = new URL(`/properties/${encodeURIComponent(params.id)}`, origin);
  const images = property?.image_url ? [{ url: property.image_url, alt: property.title }] : [];

  return {
    title,
    description,
    metadataBase: origin,
    alternates: { canonical: url },
    openGraph: { type: "website", url, title, description, images },
    twitter: { card: "summary_large_image", title, description, images },
  };
}

export default function PropertyPage({ params }: { params: { id: string } }) {
  return <PropertyDetailClient id={params.id} />;
}
