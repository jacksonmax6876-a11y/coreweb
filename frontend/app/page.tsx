"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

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
  status: string;
  source_name: string;
  featured: boolean;
};

const money = (amount: number, category: string) =>
  `₦${new Intl.NumberFormat("en-NG", { maximumFractionDigits: 0 }).format(amount)}${category === "rent" ? " / year" : ""}`;

export default function Home() {
  const [items, setItems] = useState<Property[]>([]);
  const [category, setCategory] = useState("");
  const [city, setCity] = useState("");
  const [type, setType] = useState("");
  const [max, setMax] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    const params = new URLSearchParams();
    if (category) params.set("category", category);
    if (city) params.set("city", city);
    if (type) params.set("property_type", type);
    if (max) params.set("max_price", max);
    if (query) params.set("q", query);
    try {
      const response = await fetch(`${API}/api/properties?${params.toString()}`);
      if (response.ok) setItems(await response.json());
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <>
      <nav className="nav">
        <div className="nav-inner container">
          <Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link>
          <div className="navlinks"><a href="#discover">Marketplace</a><a href="#how">How it works</a><Link href="/agent">For agents</Link></div>
          <div className="nav-actions"><Link className="nav-signin" href="/auth">Sign in</Link><Link className="btn btn-small" href="/auth?mode=register">Create account</Link></div>
        </div>
      </nav>

      <header className="hero">
        <div className="container hero-content">
          <div className="eyebrow"><span className="eyebrow-dot" /> ONE NETWORK. MORE PROPERTY OPPORTUNITIES.</div>
          <h1>Make room for<br /><span>what comes next.</span></h1>
          <p>A trusted network of Nigerian real estate agents, client requirements and administrator-approved properties. Collaborate and find the right opportunity.</p>
          <a className="hero-link" href="#discover">Explore available properties <span aria-hidden="true">↓</span></a>
          <div className="searchbox">
            <label className="field"><span>Looking to</span><select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">Buy or rent</option><option value="sale">Buy</option><option value="rent">Rent</option></select></label>
            <label className="field"><span>Location</span><input placeholder="City or neighbourhood" value={city} onChange={(event) => setCity(event.target.value)} /></label>
            <label className="field"><span>Property type</span><select value={type} onChange={(event) => setType(event.target.value)}><option value="">All properties</option>{["Apartment", "Duplex", "House", "Land", "Office", "Shop"].map((item) => <option key={item}>{item}</option>)}</select></label>
            <button className="btn search-button" onClick={() => void load()}>Search properties <span aria-hidden="true">→</span></button>
          </div>
        </div>
      </header>

      <main id="discover" className="container section">
        <div className="sectionhead">
          <div><div className="eyebrow eyebrow-dark">THE COLLECTION</div><h2>Find your next place</h2><p className="muted">Browse available properties from participating agents and approved sources.</p></div>
          <span className="result-count">{items.length} {items.length === 1 ? "property" : "properties"}</span>
        </div>
        <div className="filters">
          <label className="search-input"><span aria-hidden="true">⌕</span><input aria-label="Search by title or area" placeholder="Search by title or neighbourhood" value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void load(); }} /></label>
          <label className="budget-input"><span>Maximum budget</span><input aria-label="Maximum budget in naira" type="number" min="0" placeholder="Any budget (₦)" value={max} onChange={(event) => setMax(event.target.value)} /></label>
          <button className="btn btn-outline" onClick={() => void load()}>Apply filters</button>
          <button className="text-button" onClick={() => { setCategory(""); setCity(""); setType(""); setMax(""); setQuery(""); window.setTimeout(() => void load(), 0); }}>Clear all</button>
        </div>

        {loading ? <p className="muted loading-state">Finding properties…</p> : items.length === 0 ? <div className="empty empty-state"><strong>No properties available just yet.</strong><p>New listings will appear here as agents publish them. Are you an agent? Add your first property.</p><Link className="btn btn-small" href="/agent">List a property <span aria-hidden="true">→</span></Link></div> :
          <div className="cards">{items.map((property) => (
            <Link href={`/properties/${property.id}`} className="card" key={property.id}>
              <div className="photo">{property.image_url && <img src={property.image_url} alt={property.title} />}              <span className="pill">{property.featured ? "FEATURED" : property.category === "sale" ? "FOR SALE" : "FOR RENT"}</span></div>
              <div className="cardbody">
                <div className="card-meta-top"><span>{property.property_type}</span><span>{property.city}, {property.state}</span></div>
                <div className="price">{money(Number(property.price), property.category)}</div>
                <h3>{property.title}</h3>
                <div className="meta"><span>{property.bedrooms} beds</span><span>{property.bathrooms} baths</span><span>Details ↗</span></div>
              </div>
            </Link>
          ))}</div>}
      </main>

      <section id="how" className="container section">
        <div className="trust-panel"><div className="trust-copy"><div className="eyebrow eyebrow-dark">A BETTER WAY TO SEARCH</div><h2>Find the right place.<br />Move with confidence.</h2><p className="muted">Explore homes from participating agents and permitted sources, all in one considered experience. Confirm availability, ownership and legal title independently before any transaction.</p><Link className="btn" href="/agent">List a property <span aria-hidden="true">→</span></Link></div><div className="trust-steps"><div><span>01</span><section><strong>Explore</strong><p>Search available listings by location, type and budget.</p></section></div><div><span>02</span><section><strong>Compare</strong><p>Review the details that matter before you reach out.</p></section></div><div><span>03</span><section><strong>Connect</strong><p>Contact the listing professional directly with questions.</p></section></div></div></div>
      </section>
      <footer className="footer"><div className="container footer-inner"><div><strong>COREWEB <span>PROPULSE</span></strong><p>Find your next move.</p></div><small>© {new Date().getFullYear()} CoreWeb. Listing information can change. Please verify details with the source.</small></div></footer>
    </>
  );
}
