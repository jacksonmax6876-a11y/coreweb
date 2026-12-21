"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import SharePropertyButtons from "../../SharePropertyButtons";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type Property = {
  id: number;
  title: string;
  description: string;
  category: string;
  property_type: string;
  price: number;
  currency: string;
  state: string;
  city: string;
  area: string;
  bedrooms: number;
  bathrooms: number;
  image_url: string | null;
  source_url: string | null;
  source_name: string;
  agent_name: string | null;
  agent_phone: string | null;
  owner_agent_id: number | null;
  status: string;
};

export default function PropertyDetailClient({ id }: { id: string }) {
  const [property, setProperty] = useState<Property | null>(null);
  const [form, setForm] = useState({ buyer_name: "", buyer_email: "", buyer_phone: "", message: "I'm interested in this property. Please contact me with more information." });
  const [message, setMessage] = useState("");
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    let active = true;
    fetch(`${API}/api/properties/${id}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("Property not found.");
        return response.json();
      })
      .then((data: Property) => {
        if (active) setProperty(data);
      })
      .catch((reason: unknown) => {
        if (active) setLoadError(reason instanceof Error ? reason.message : "Could not load this property.");
      });
    return () => { active = false; };
  }, [id]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setMessage("");
    try {
      const response = await fetch(`${API}/api/enquiries`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, property_id: Number(id) }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not submit enquiry");
      setMessage("Your enquiry has been received. The platform has recorded your request.");
    } catch (reason: unknown) {
      setMessage(reason instanceof Error ? reason.message : "Could not submit enquiry.");
    }
  }

  const header = <nav className="nav"><div className="nav-inner container"><Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link><div className="navlinks"><Link href="/">Explore properties</Link><Link href="/agent">For agents</Link></div><Link className="nav-signin" href="/auth">Sign in</Link></div></nav>;
  if (!property) return <>{header}<main className="container section"><Link className="back-link" href="/">← Back to explore</Link><p className={loadError ? "form-error" : "muted"}>{loadError || "Loading property…"}</p></main></>;

  const phone = property.agent_phone?.replace(/[^\d]/g, "") || "";
  const whatsapp = phone ? `https://wa.me/${phone.startsWith("0") ? `234${phone.slice(1)}` : phone}` : "";
  return <>{header}<main className="container section"><Link className="back-link" href="/">← Back to explore</Link><div className="detail">
    <div>{property.image_url && <img src={property.image_url} alt={property.title} />}<h1>{property.title}</h1><p className="muted">⌖ {property.area}, {property.city}, {property.state}</p><h2>₦{Number(property.price).toLocaleString("en-NG")}{property.category === "rent" ? " / year" : ""}</h2><p>{property.description}</p><div className="meta"><span>{property.bedrooms} bedrooms</span><span>{property.bathrooms} bathrooms</span><span>{property.property_type}</span></div>
      <SharePropertyButtons title={`${property.title} — ₦${Number(property.price).toLocaleString("en-NG")}`} />
      <p className="status">Status: {property.status.replaceAll("_", " ")}</p><p className="muted">Listing source: {property.source_name}</p>{property.source_url && <p><a className="detail-link" href={property.source_url} target="_blank" rel="noreferrer">View original listing ↗</a></p>}
      {property.owner_agent_id && <p><Link className="detail-link" href={`/agents/${property.owner_agent_id}`}>View {property.agent_name || "agent"}’s public profile ↗</Link></p>}
    </div>
    <aside className="panel"><h2>Contact about this property</h2><p className="muted">Send an enquiry. The listing contact must be confirmed before any transaction.</p>{property.agent_name && <p><strong>{property.agent_name}</strong><br />{property.source_name}</p>}{property.agent_phone && <p><strong>{property.agent_phone}</strong></p>}{property.agent_phone && <div className="contact-actions"><a className="btn" href={`tel:${property.agent_phone}`}>Call agent</a>{whatsapp && <a className="btn btn-soft" href={whatsapp} target="_blank" rel="noreferrer">WhatsApp</a>}</div>}<hr />{message && <div className="notice">{message}</div>}<form className="form" onSubmit={submit}><label className="input-label">Your name<input required placeholder="Full name" value={form.buyer_name} onChange={(event) => setForm({ ...form, buyer_name: event.target.value })} /></label><label className="input-label">Email address<input required type="email" placeholder="you@example.com" value={form.buyer_email} onChange={(event) => setForm({ ...form, buyer_email: event.target.value })} /></label><label className="input-label">Phone number<input required placeholder="+234 ..." value={form.buyer_phone} onChange={(event) => setForm({ ...form, buyer_phone: event.target.value })} /></label><label className="input-label">Message<textarea rows={5} required value={form.message} onChange={(event) => setForm({ ...form, message: event.target.value })} /></label><button className="btn">Send enquiry <span aria-hidden="true">→</span></button></form></aside>
  </div></main></>;
}
