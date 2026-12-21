"use client";

import { ChangeEvent, FormEvent, useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const initial = {
  title: "", description: "", category: "rent", property_type: "Apartment", price: "",
  state: "", city: "", area: "", bedrooms: "0", bathrooms: "0",
  agent_name: "", agency_name: "", agent_phone: "",
};

type Session = { access_token: string; user: { full_name: string; role: string; whatsapp_phone?: string | null } };

export default function Agent() {
  const [form, setForm] = useState(initial);
  const [session, setSession] = useState<Session | null>(null);
  const [checkedSession, setCheckedSession] = useState(false);
  const [message, setMessage] = useState("");
  const [image, setImage] = useState<File | null>(null);
  const [preview, setPreview] = useState("");
  const [pending, setPending] = useState(false);
  const [whatsappInput, setWhatsappInput] = useState("");

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("propulse.auth");
      if (saved) {
        const account = JSON.parse(saved) as Session;
        setSession(account);
        setForm((current) => ({ ...current, agent_phone: account.user.whatsapp_phone || "" }));
      }
    } catch {
      window.localStorage.removeItem("propulse.auth");
    } finally {
      setCheckedSession(true);
    }
  }, []);

  function chooseImage(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] || null;
    setImage(selected);
    setPreview((current) => {
      if (current) URL.revokeObjectURL(current);
      return selected ? URL.createObjectURL(selected) : "";
    });
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    if (!image) {
      setMessage("Upload a genuine property photo from your device before submitting.");
      return;
    }
    setMessage("");
    setPending(true);
    try {
      let imageUrl: string | null = null;
      if (image) {
        const upload = new FormData();
        upload.append("image", image);
        const uploadResponse = await fetch(`${API}/api/uploads/image`, {
          method: "POST",
          headers: { Authorization: `Bearer ${session.access_token}` },
          body: upload,
        });
        const uploadData = await uploadResponse.json();
        if (!uploadResponse.ok) throw new Error(uploadData.detail || "Could not upload this image");
        imageUrl = uploadData.image_url;
      }

      const response = await fetch(`${API}/api/properties`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}` },
        body: JSON.stringify({
          ...form,
          price: Number(form.price),
          bedrooms: Number(form.bedrooms),
          bathrooms: Number(form.bathrooms),
          image_url: imageUrl,
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail?.[0]?.msg || data.detail || "Could not publish property");
      setForm(initial);
      setImage(null);
      setPreview((current) => { if (current) URL.revokeObjectURL(current); return ""; });
      setMessage(`Your property has been submitted for administrator approval. Search unlocks after five distinct properties are approved. Reference #${data.id}.`);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Something went wrong. Please try again.");
    } finally {
      setPending(false);
    }
  }

  const header = <nav className="nav"><div className="nav-inner container"><Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link><div className="navlinks"><Link href="/">Marketplace</Link><Link href="/agent/dashboard">Agent dashboard</Link></div><Link className="nav-signin" href="/auth">Sign in</Link></div></nav>;

  if (!checkedSession) return <>{header}<main className="container section"><p className="muted">Checking your account…</p></main></>;
  if (!session || session.user.role !== "agent") {
    return <>{header}<main className="container agent-page"><section className="panel agent-gate"><div className="eyebrow eyebrow-dark">FOR PROPERTY PROFESSIONALS</div><h1>{session ? "Administrator access is separate from agent listings." : "Share your property with the right people."}</h1><p className="muted">{session ? "Sign out, then use an agent account to publish properties." : "Create a real estate agent account to publish property, match client requests and collaborate."}</p><div className="agent-gate-actions">{session ? <button className="btn btn-outline" onClick={() => { window.localStorage.removeItem("propulse.auth"); window.location.reload(); }}>Sign out</button> : <Link className="btn" href="/auth?mode=register&next=%2Fagent">Create an agent account <span aria-hidden="true">→</span></Link>}</div></section></main></>;
  }

  if (!session.user.whatsapp_phone) {
    async function saveWhatsapp(event: FormEvent<HTMLFormElement>) {
      event.preventDefault();
      setMessage("");
      try {
        const response = await fetch(`${API}/api/agent/profile/whatsapp`, {
          method: "PUT",
          headers: { "Content-Type": "application/json", Authorization: `Bearer ${session!.access_token}` },
          body: JSON.stringify({ whatsapp_phone: whatsappInput }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Could not save your WhatsApp number");
        const updated = { ...session!, user: { ...session!.user, whatsapp_phone: data.whatsapp_phone } };
        window.localStorage.setItem("propulse.auth", JSON.stringify(updated));
        setSession(updated);
      } catch (reason) {
        setMessage(reason instanceof Error ? reason.message : "Could not save your WhatsApp number");
      }
    }
    return <>{header}<main className="container agent-page"><section className="panel agent-gate"><div className="eyebrow eyebrow-dark">COMPLETE YOUR AGENT PROFILE</div><h1>Add your WhatsApp number.</h1><p className="muted">This existing account needs a contact number before it can list or search for property.</p>{message && <div className="form-error" role="alert">{message}</div>}<form className="form" onSubmit={saveWhatsapp}><label className="input-label">WhatsApp number<input required type="tel" minLength={7} maxLength={40} placeholder="+234 ..." value={whatsappInput} onChange={(event) => setWhatsappInput(event.target.value)} /></label><button className="btn">Save number</button></form></section></main></>;
  }

  return <>{header}
    <main className="container agent-page">
      <div className="agent-intro"><div><div className="eyebrow eyebrow-dark">AGENT STUDIO</div><h1>Bring your listing<br />to the right audience.</h1><p className="muted">Submit genuine properties for administrator approval. Agent search unlocks when five distinct listings are approved.</p><Link className="btn btn-outline" href="/agent/dashboard">Open agent dashboard →</Link></div><div className="agent-user"><span className="avatar">{session.user.full_name.slice(0, 1).toUpperCase()}</span><div><strong>{session.user.full_name}</strong><span>Real estate agent</span></div><button className="text-button" onClick={() => { window.localStorage.removeItem("propulse.auth"); window.location.href = "/"; }}>Sign out</button></div></div>
      <div className="agent-form-layout">
        <section className="panel listing-panel"><div className="form-section-heading"><span>01</span><div><h2>Property details</h2><p className="muted">Tell people what makes this place worth seeing.</p></div></div>
          {message && <div className={message.startsWith("Your listing") ? "notice" : "form-error"} role="status">{message}</div>}
          <form className="form listing-form" onSubmit={submit}>
            <label className="input-label">Listing title<input required minLength={5} maxLength={255} placeholder="e.g. Bright 3-bedroom apartment in Ikeja" value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></label>
            <label className="input-label">Description<textarea required minLength={10} maxLength={3000} rows={5} placeholder="Share the key details someone should know before arranging a viewing." value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
            <div className="form-grid">
              <label className="input-label">Listing type<select value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}><option value="rent">For rent</option><option value="sale">For sale</option></select></label>
              <label className="input-label">Property type<select value={form.property_type} onChange={(event) => setForm({ ...form, property_type: event.target.value })}>{["Apartment", "Duplex", "House", "Land", "Office", "Shop"].map((item) => <option key={item}>{item}</option>)}</select></label>
              <label className="input-label">Price in naira<input required type="number" min="1" placeholder="e.g. 4500000" value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} /></label>
              <label className="input-label">State<input required placeholder="e.g. Lagos" value={form.state} onChange={(event) => setForm({ ...form, state: event.target.value })} /></label>
              <label className="input-label">City<input required placeholder="e.g. Ikeja" value={form.city} onChange={(event) => setForm({ ...form, city: event.target.value })} /></label>
              <label className="input-label">Area or neighbourhood<input placeholder="e.g. Alausa" value={form.area} onChange={(event) => setForm({ ...form, area: event.target.value })} /></label>
              <label className="input-label">Bedrooms<input required type="number" min="0" max="100" value={form.bedrooms} onChange={(event) => setForm({ ...form, bedrooms: event.target.value })} /></label>
              <label className="input-label">Bathrooms<input required type="number" min="0" max="100" value={form.bathrooms} onChange={(event) => setForm({ ...form, bathrooms: event.target.value })} /></label>
            </div>
            <div className="form-section-heading contact-heading"><span>02</span><div><h2>Contact details</h2><p className="muted">How interested people can reach you.</p></div></div>
            <div className="form-grid">
              <label className="input-label">Agent name<input required placeholder="Your full name" value={form.agent_name} onChange={(event) => setForm({ ...form, agent_name: event.target.value })} /></label>
              <label className="input-label">Agency or company<input required placeholder="Agency name" value={form.agency_name} onChange={(event) => setForm({ ...form, agency_name: event.target.value })} /></label>
              <label className="input-label">WhatsApp number<input required type="tel" readOnly value={session.user.whatsapp_phone || ""} /></label>
            </div>
            <button className="btn publish-button" disabled={pending || !image}>{pending ? "Submitting listing…" : "Submit listing for review"} <span aria-hidden="true">→</span></button>
          </form>
        </section>
        <aside className="listing-aside">
          <section className="panel image-panel"><div className="form-section-heading"><span>03</span><div><h2>Property photos</h2><p className="muted">A distinct device photo is required for every listing.</p></div></div>
            <label className={`upload-box ${preview ? "has-preview" : ""}`} htmlFor="property-image">
              {preview ? <><img src={preview} alt="Selected property preview" /><span className="replace-photo">Change photo</span></> : <><span className="upload-icon">↑</span><strong>Choose a photo</strong><span className="muted">JPG, PNG, WEBP or GIF · up to 5 MB</span></>}
            </label>
            <input id="property-image" className="visually-hidden" type="file" accept="image/jpeg,image/png,image/webp,image/gif" onChange={chooseImage} />
            {image && <button className="text-button remove-photo" type="button" onClick={() => { setImage(null); setPreview((current) => { if (current) URL.revokeObjectURL(current); return ""; }); }}>Remove photo</button>}
            <p className="image-note">Use photos you own or are authorised to share. Images are stored with your listing.</p>
          </section>
          <section className="review-note"><span>✓</span><div><strong>Built on trust</strong><p>Every new listing is submitted for confirmation. Keep details accurate and current.</p></div></section>
        </aside>
      </div>
    </main>
  </>;
}
