"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type PublicProperty = {
  id: number;
  title: string;
  category: string;
  property_type: string;
  price: number;
  city: string;
  state: string;
  area: string;
  bedrooms: number;
  bathrooms: number;
  image_url: string | null;
  featured: boolean;
};

type PublicAgent = {
  id: number;
  full_name: string;
  agency_name: string | null;
  whatsapp_phone: string | null;
  verification_status: string;
  properties: PublicProperty[];
};

const money = (price: number, category: string) =>
  `₦${new Intl.NumberFormat("en-NG", { maximumFractionDigits: 0 }).format(price)}${category === "rent" ? " / year" : ""}`;

export default function PublicAgentPage({ params }: { params: { id: string } }) {
  const [agent, setAgent] = useState<PublicAgent | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetch(`${API}/api/public/agents/${encodeURIComponent(params.id)}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("This agent profile is unavailable.");
        return response.json();
      })
      .then((data: PublicAgent) => {
        if (active) setAgent(data);
      })
      .catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load this agent profile.");
      });
    return () => { active = false; };
  }, [params.id]);

  const header = <nav className="nav"><div className="nav-inner container"><Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link><div className="navlinks"><Link href="/">Explore properties</Link><Link href="/agent">For agents</Link></div><Link className="nav-signin" href="/auth">Sign in</Link></div></nav>;
  if (!agent) return <>{header}<main className="container section"><p className={error ? "form-error" : "muted"}>{error || "Loading agent profile…"}</p><Link className="back-link" href="/">← Back to explore</Link></main></>;

  const phone = agent.whatsapp_phone?.replace(/[^\d]/g, "") || "";
  const whatsapp = phone ? `https://wa.me/${phone.startsWith("0") ? `234${phone.slice(1)}` : phone}` : "";
  return <>{header}<main className="container section">
    <section className="agent-public-hero">
      <div className="agent-avatar" aria-hidden="true">{agent.full_name.trim().charAt(0).toUpperCase()}</div>
      <div className="agent-public-info">
        <div className="eyebrow eyebrow-dark">REAL ESTATE PROFESSIONAL</div>
        <h1>{agent.full_name}</h1>
        <p>{agent.agency_name || "Independent agent"}</p>
        <span className={`verification-pill${agent.verification_status === "verified" ? " is-verified" : ""}`}>
          {agent.verification_status === "verified" ? "Verified agent" : "Not yet verified"}
        </span>
        {phone && <div className="contact-actions"><a className="btn btn-small" href={`tel:${agent.whatsapp_phone}`}>Call agent</a><a className="btn btn-soft btn-small" href={whatsapp} target="_blank" rel="noreferrer">WhatsApp</a></div>}
      </div>
    </section>

    <section className="agent-public-listings">
      <div className="sectionhead"><div><div className="eyebrow eyebrow-dark">APPROVED LISTINGS</div><h2>Properties from {agent.full_name}</h2><p className="muted">Only currently approved properties are shown on this profile.</p></div><span className="result-count">{agent.properties.length} {agent.properties.length === 1 ? "property" : "properties"}</span></div>
      {!agent.properties.length ? <div className="empty">This agent has no approved properties yet.</div> :
        <div className="cards">{agent.properties.map((property) => <Link href={`/properties/${property.id}`} className="card" key={property.id}>
          <div className="photo">{property.image_url && <img src={property.image_url} alt={property.title} />}<span className="pill">{property.featured ? "FEATURED" : property.category === "sale" ? "FOR SALE" : "FOR RENT"}</span></div>
          <div className="cardbody"><div className="card-meta-top"><span>{property.property_type}</span><span>{property.city}, {property.state}</span></div><div className="price">{money(Number(property.price), property.category)}</div><h3>{property.title}</h3><div className="meta"><span>{property.bedrooms} beds</span><span>{property.bathrooms} baths</span><span>{property.area}</span></div></div>
        </Link>)}</div>}
    </section>
  </main></>;
}
