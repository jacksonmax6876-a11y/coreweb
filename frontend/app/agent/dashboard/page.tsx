"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type Session = { access_token: string; user: { role: string; full_name: string } };
type Dashboard = {
  agent: { id: number; full_name: string; whatsapp_phone: string | null; referral_code: string; setup_complete: boolean; collaboration_enabled: boolean };
  approved_properties: number;
  properties_to_unlock_search: number;
  search_access_override: boolean;
  search_unlocked: boolean;
  total_properties: number;
  successful_referrals: number;
  referral_rewards: Array<{ milestone: number; plan: string; created_at: string }>;
  successful_connections: number;
  free_connections_remaining: number;
  active_subscription: { plan: string; expires_at: string; source: string } | null;
  unread_notifications: number;
};
type Property = { id: number; title: string; price: number; category: string; city: string; state: string; status: string; featured: boolean; image_url?: string | null; collaboration_available?: boolean };
type Match = { id: number; role: string; status: string; property: Property; request: { id: number; client_reference: string | null } };
type Collaboration = {
  id: number;
  status: string;
  incoming: boolean;
  other_agent: string;
  property: Property | null;
  connection: { id: number; status: string; agent_confirmed: boolean } | null;
  agreement: { commission_type: string; commission_value: number; terms: string; status: string; both_accepted: boolean } | null;
};
type Payment = { id: number; plan: string; amount: number; payment_reference: string; status: string; admin_note: string; created_at: string };
type SubscriptionHistory = { id: number; plan: string; source: string; status: string; starts_at: string; expires_at: string };
type Notification = { id: number; match_id: number; message: string; read: boolean; created_at: string };
type ReferralDashboard = {
  referral_code: string;
  successful_count: number;
  next_reward: string | null;
  next_milestone: number | null;
  referrals: Array<{ agent_name: string; status: string; created_at: string; qualified_at: string | null }>;
  rewards: Array<{ milestone: number; plan: string; created_at: string }>;
};
type SearchFilters = { category: string; state: string; city: string; property_type: string; max_price: string };

function decodeKey(value: string) {
  const padded = value + "=".repeat((4 - (value.length % 4)) % 4);
  return Uint8Array.from(atob(padded.replace(/-/g, "+").replace(/_/g, "/")), (char) => char.charCodeAt(0));
}

export default function AgentDashboard() {
  const [session, setSession] = useState<Session | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [properties, setProperties] = useState<Property[]>([]);
  const [requests, setRequests] = useState<Array<Record<string, unknown>>>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [collaborations, setCollaborations] = useState<Collaboration[]>([]);
  const [payments, setPayments] = useState<Payment[]>([]);
  const [subscriptions, setSubscriptions] = useState<SubscriptionHistory[]>([]);
  const [referrals, setReferrals] = useState<ReferralDashboard | null>(null);
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [opayInstructions, setOpayInstructions] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [searchFilters, setSearchFilters] = useState<SearchFilters>({ category: "rent", state: "", city: "", property_type: "", max_price: "" });
  const [searchResults, setSearchResults] = useState<Property[]>([]);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<File | null>(null);
  const [plan, setPlan] = useState("pro");
  const [paymentReference, setPaymentReference] = useState("");
  const [commissionValue, setCommissionValue] = useState("5");
  const [requestForm, setRequestForm] = useState({ client_reference: "", category: "rent", property_type: "", state: "", city: "", min_price: "", max_price: "", min_bedrooms: "0", notes: "" });

  const api = useCallback(async <T,>(path: string, token: string, options?: RequestInit): Promise<T> => {
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: { ...(options?.headers || {}), Authorization: `Bearer ${token}` },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request could not be completed.");
    return data as T;
  }, []);

  const reload = useCallback(async (token: string) => {
    const [summary, listings, savedRequests, foundMatches, collabs, history, subscriptionHistory, referralData, alerts, instructions] = await Promise.all([
      api<Dashboard>("/api/agent/dashboard", token),
      api<Property[]>("/api/agent/properties", token),
      api<Array<Record<string, unknown>>>("/api/agent/requests", token),
      api<Match[]>("/api/agent/matches", token),
      api<Collaboration[]>("/api/agent/collaborations", token),
      api<Payment[]>("/api/agent/payments", token),
      api<SubscriptionHistory[]>("/api/agent/subscriptions", token),
      api<ReferralDashboard>("/api/agent/referrals", token),
      api<Notification[]>("/api/agent/notifications", token),
      api<{ instructions: string }>("/api/agent/payment-instructions", token),
    ]);
    setDashboard(summary);
    setProperties(listings);
    setRequests(savedRequests);
    setMatches(foundMatches);
    setCollaborations(collabs);
    setPayments(history);
    setSubscriptions(subscriptionHistory);
    setReferrals(referralData);
    setNotifications(alerts);
    setOpayInstructions(instructions.instructions);
  }, [api]);

  useEffect(() => {
    const stored = window.localStorage.getItem("propulse.auth");
    if (!stored) {
      window.location.assign("/auth?next=%2Fagent%2Fdashboard");
      return;
    }
    try {
      const current = JSON.parse(stored) as Session;
      if (current.user.role !== "agent") {
        window.location.assign(current.user.role === "admin" ? "/admin" : "/auth");
        return;
      }
      setSession(current);
      void reload(current.access_token).catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Could not load your agent dashboard.");
      });
    } catch {
      window.localStorage.removeItem("propulse.auth");
      window.location.assign("/auth?next=%2Fagent%2Fdashboard");
    }
  }, [reload]);

  async function perform(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      if (session) await reload(session.access_token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The request could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  async function saveRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    await perform(async () => {
      const result = await api<{ id: number; new_matches: number }>("/api/agent/requests", session.access_token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...requestForm,
          min_price: requestForm.min_price ? Number(requestForm.min_price) : null,
          max_price: Number(requestForm.max_price),
          min_bedrooms: Number(requestForm.min_bedrooms),
          property_type: requestForm.property_type || null,
        }),
      });
      setNotice(`Saved client request #${result.id}. ${result.new_matches} matching properties found.`);
      setRequestForm({ client_reference: "", category: "rent", property_type: "", state: "", city: "", min_price: "", max_price: "", min_bedrooms: "0", notes: "" });
    });
  }

  async function searchProperties(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    await perform(async () => {
      const params = new URLSearchParams();
      Object.entries(searchFilters).forEach(([key, value]) => { if (value) params.set(key, value); });
      const results = await api<Property[]>(`/api/agent/property-search?${params}`, session.access_token);
      setSearchResults(results);
      setNotice(`${results.length} approved properties match these filters.`);
    });
  }

  async function updateCollaborationPreference(enabled: boolean) {
    if (!session) return;
    await perform(async () => {
      await api("/api/agent/profile/collaboration", session.access_token, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled }),
      });
      setNotice(enabled ? "Collaboration enabled. You can send and receive requests." : "Collaboration disabled. Your search and matching access is unchanged.");
    });
  }

  async function collaborate(match: Match) {
    if (!session) return;
    await perform(async () => {
      await api("/api/agent/collaborations", session.access_token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          match_id: match.id,
          commission_type: "percent",
          commission_value: Number(commissionValue),
          terms: "Commission payable on successful completion, subject to the agreed transaction.",
        }),
      });
      setNotice("Collaboration request and commission proposal sent to the other agent.");
    });
  }

  async function respondCollaboration(id: number, accept: boolean) {
    if (!session) return;
    await perform(async () => {
      await api(`/api/agent/collaborations/${id}/respond`, session.access_token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ accept }),
      });
      setNotice(accept ? "Collaboration accepted. Both agents can confirm client contact." : "Collaboration declined.");
    });
  }

  async function confirmConnection(id: number) {
    if (!session) return;
    await perform(async () => {
      const result = await api<{ status: string }>(`/api/agent/connections/${id}/confirm`, session.access_token, { method: "POST" });
      setNotice(result.status === "successful" ? "Both agents confirmed. This is now a successful property connection." : "Your confirmation is saved. The other agent must also confirm.");
    });
  }

  async function submitPayment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session || !receipt) {
      setError("Choose the payment receipt from your device.");
      return;
    }
    await perform(async () => {
      const body = new FormData();
      body.append("plan", plan);
      body.append("payment_reference", paymentReference);
      body.append("receipt", receipt);
      const response = await fetch(`${API}/api/agent/payments`, { method: "POST", headers: { Authorization: `Bearer ${session.access_token}` }, body });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not submit your payment for review.");
      setNotice(`Payment submission #${result.id} is awaiting administrator review.`);
      setPaymentReference("");
      setReceipt(null);
    });
  }

  async function enablePush() {
    if (!session || !("serviceWorker" in navigator) || !("PushManager" in window)) {
      setError("This browser does not support push notifications.");
      return;
    }
    await perform(async () => {
      const keyResponse = await fetch(`${API}/api/pwa/public-key`);
      const { public_key: publicKey } = await keyResponse.json() as { public_key: string };
      if (!publicKey) throw new Error("Push notifications are not configured on this server yet.");
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: decodeKey(publicKey) });
      const response = await fetch(`${API}/api/agent/push-subscriptions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}` },
        body: JSON.stringify(subscription),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Could not enable push notifications.");
      setNotice("Push notifications are enabled for this device.");
    });
  }

  async function toggleFeatured(property: Property) {
    if (!session) return;
    await perform(async () => {
      await api(`/api/agent/properties/${property.id}/featured`, session.access_token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ featured: !property.featured }),
      });
      setNotice(property.featured ? "Featured placement removed." : "Your property is featured.");
    });
  }

  async function markRead(notification: Notification) {
    if (!session || notification.read) return;
    await perform(() => api(`/api/agent/notifications/${notification.id}/read`, session.access_token, { method: "POST" }));
  }

  function setReceiptFile(event: ChangeEvent<HTMLInputElement>) {
    setReceipt(event.target.files?.[0] || null);
  }

  const money = (value: number) => `₦${new Intl.NumberFormat("en-NG", { maximumFractionDigits: 0 }).format(value)}`;

  return (
    <>
      <nav className="nav"><div className="nav-inner container"><Link className="brand" href="/">COREWEB <span>PROPULSE</span></Link><div className="navlinks"><Link href="/">Marketplace</Link><Link href="/agent">Upload a property</Link></div></div></nav>
      <main className="container agent-dashboard">
        <header className="dashboard-heading">
          <div><div className="eyebrow eyebrow-dark">ONE NETWORK. MORE PROPERTY OPPORTUNITIES.</div><h1>Agent network</h1><p className="muted">Welcome, {dashboard?.agent.full_name || session?.user.full_name}. Match client requirements and grow your network.</p></div>
          <div className="dashboard-heading-actions">
            <Link className="btn btn-outline" href="/">Browse marketplace <span aria-hidden="true">↗</span></Link>
            {dashboard?.agent.id && <Link className="btn btn-outline" href={`/agents/${dashboard.agent.id}`}>View public profile</Link>}
            <button className="btn btn-outline" onClick={() => void enablePush()}>Enable push notifications</button>
          </div>
        </header>
        {error && <div className="form-error" role="alert">{error}</div>}
        {notice && <div className="notice" role="status">{notice}</div>}
        {dashboard && <>
          {!dashboard.agent.setup_complete && <div className="form-error">Add your WhatsApp number on the <Link href="/agent">agent profile page</Link> before listing or searching.</div>}
          <div className="dashboard-stats">
            <article><span>Approved properties</span><strong>{dashboard.approved_properties}/5</strong><small>{dashboard.search_access_override && dashboard.approved_properties < 5 ? dashboard.agent.setup_complete ? "Administrator granted early search access" : "Administrator grant set; WhatsApp setup required" : dashboard.properties_to_unlock_search ? `${dashboard.properties_to_unlock_search} more needed to unlock search` : "Client property search unlocked"}</small></article>
            <article><span>Successful connections</span><strong>{dashboard.successful_connections}</strong><small>{dashboard.free_connections_remaining ? "One free successful connection available" : dashboard.active_subscription ? `${dashboard.active_subscription.plan} active` : "Subscription needed for another connection"}</small></article>
            <article><span>Subscription</span><strong>{dashboard.active_subscription?.plan || "No active plan"}</strong><small>{dashboard.active_subscription ? `Expires ${new Date(dashboard.active_subscription.expires_at).toLocaleDateString()}` : "Choose Pro or Premium below"}</small></article>
            <article><span>Successful referrals</span><strong>{dashboard.successful_referrals}</strong><small>5 earns Pro · 10 earns Premium</small></article>
          </div>

          <section className="panel dashboard-panel" id="profile-settings">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">PROFILE SETTINGS</span><h2>Optional agent collaboration</h2><p>Choose whether to participate in platform collaboration requests.</p></div></div>
            <label className="collaboration-toggle">
              <input type="checkbox" checked={dashboard.agent.collaboration_enabled} disabled={busy} onChange={(event) => void updateCollaborationPreference(event.target.checked)} />
              <span><strong>Allow collaboration requests</strong><small>When off, you cannot send or accept platform requests. Property uploads, search, matching and subscriptions remain available.</small></span>
            </label>
            <p className="dashboard-panel-note">You can still contact agents directly through WhatsApp from a property listing.</p>
          </section>

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">YOUR INVENTORY</span><h2>Properties and featured placements</h2><p>Only approved, distinct properties count toward the five-property search requirement.</p></div><Link className="btn btn-small" href="/agent">Add a property</Link></div>
            <div className="dashboard-list">
              {properties.map((property) => <div className="dashboard-row" key={property.id}><div><strong>{property.title}</strong><span>{property.city}, {property.state} · {money(property.price)} · {property.status.replaceAll("_", " ")}</span></div>{property.status === "active" && <button className="btn btn-outline btn-small" disabled={busy} onClick={() => void toggleFeatured(property)}>{property.featured ? "Unfeature" : "Feature"}</button>}</div>)}
              {!properties.length && <p className="muted">You haven’t submitted any properties yet.</p>}
            </div>
          </section>

          <section className="panel dashboard-panel" id="client-requests">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">CLIENT REQUIREMENTS</span><h2>Save a property request</h2><p>Matching runs automatically against approved properties from other agents.</p></div></div>
            {!dashboard.search_unlocked ? <p className="notice">Search and saved requests unlock after five distinct properties are approved by an administrator, or when an administrator grants early access. You have {dashboard.approved_properties} approved.</p> :
              <form className="form dashboard-form" onSubmit={saveRequest}>
                <div className="form-grid">
                  <label className="input-label">Client reference<input required maxLength={120} placeholder="Initials or a private reference" value={requestForm.client_reference} onChange={(event) => setRequestForm({ ...requestForm, client_reference: event.target.value })} /></label>
                  <label className="input-label">Looking to<select value={requestForm.category} onChange={(event) => setRequestForm({ ...requestForm, category: event.target.value })}><option value="rent">Rent</option><option value="sale">Buy</option></select></label>
                  <label className="input-label">State<input required value={requestForm.state} onChange={(event) => setRequestForm({ ...requestForm, state: event.target.value })} /></label>
                  <label className="input-label">City<input required value={requestForm.city} onChange={(event) => setRequestForm({ ...requestForm, city: event.target.value })} /></label>
                  <label className="input-label">Property type<input placeholder="Any type" value={requestForm.property_type} onChange={(event) => setRequestForm({ ...requestForm, property_type: event.target.value })} /></label>
                  <label className="input-label">Maximum budget (₦)<input required type="number" min="1" value={requestForm.max_price} onChange={(event) => setRequestForm({ ...requestForm, max_price: event.target.value })} /></label>
                  <label className="input-label">Minimum budget (₦)<input type="number" min="0" value={requestForm.min_price} onChange={(event) => setRequestForm({ ...requestForm, min_price: event.target.value })} /></label>
                  <label className="input-label">Minimum bedrooms<input type="number" min="0" max="100" value={requestForm.min_bedrooms} onChange={(event) => setRequestForm({ ...requestForm, min_bedrooms: event.target.value })} /></label>
                </div>
                <label className="input-label">Additional requirements<textarea rows={3} maxLength={2000} value={requestForm.notes} onChange={(event) => setRequestForm({ ...requestForm, notes: event.target.value })} /></label>
                <button className="btn" disabled={busy}>Save request and find matches</button>
              </form>}
            {requests.map((request) => <div className="dashboard-row" key={String(request.id)}><div><strong>{String(request.client_reference)} · {String(request.city)}, {String(request.state)}</strong><span>{String(request.status)} · {Array.isArray(request.matches) ? request.matches.length : 0} matching properties</span></div></div>)}
          </section>

          {dashboard.search_unlocked && <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">AGENT SEARCH</span><h2>Search approved properties for clients</h2><p>Matches from your own listings are excluded.</p></div></div>
            <form className="form dashboard-search-form" onSubmit={searchProperties}>
              <div className="form-grid">
                <label className="input-label">Looking to<select value={searchFilters.category} onChange={(event) => setSearchFilters({ ...searchFilters, category: event.target.value })}><option value="">Buy or rent</option><option value="rent">Rent</option><option value="sale">Buy</option></select></label>
                <label className="input-label">State<input value={searchFilters.state} onChange={(event) => setSearchFilters({ ...searchFilters, state: event.target.value })} /></label>
                <label className="input-label">City<input value={searchFilters.city} onChange={(event) => setSearchFilters({ ...searchFilters, city: event.target.value })} /></label>
                <label className="input-label">Property type<input value={searchFilters.property_type} onChange={(event) => setSearchFilters({ ...searchFilters, property_type: event.target.value })} /></label>
                <label className="input-label">Maximum budget (₦)<input type="number" min="0" value={searchFilters.max_price} onChange={(event) => setSearchFilters({ ...searchFilters, max_price: event.target.value })} /></label>
              </div>
              <button className="btn btn-outline" disabled={busy}>Search properties</button>
            </form>
            <label className="input-label collaboration-commission">Proposed commission (%)<input type="number" min="0.01" max="100" step="0.01" value={commissionValue} onChange={(event) => setCommissionValue(event.target.value)} /></label>
            <div className="dashboard-list">{searchResults.map((property) => {
              const foundMatch = matches.find((match) => match.property.id === property.id && match.status === "new");
              return <div className="dashboard-row" key={property.id}><div><strong>{property.title}</strong><span>{property.city}, {property.state} · {money(property.price)}</span></div><div className="dashboard-row-actions"><Link className="btn btn-outline btn-small" href={`/properties/${property.id}`}>View listing</Link>{dashboard.agent.collaboration_enabled && foundMatch?.property.collaboration_available && <button className="btn btn-small" disabled={busy} onClick={() => void collaborate(foundMatch)}>Request collaboration</button>}</div></div>;
            })}</div>
          </section>}

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">PROPERTY MATCHES</span><h2>Automatic matches</h2><p>Both agents receive an in-app notification. Turn on browser push for supported devices.</p></div></div>
            <div className="dashboard-list">{matches.map((match) => <div className="dashboard-row" key={match.id}><div><strong>{match.property.title}</strong><span>{match.role} · {match.property.city}, {match.property.state} · {match.status}</span></div><a className="btn btn-outline btn-small" href={`/properties/${match.property.id}`}>View property</a></div>)}
              {!matches.length && <p className="muted">No matches yet. New matches appear when client requests and approved listings fit.</p>}</div>
          </section>

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">COLLABORATION</span><h2>Agent requests and commission agreements</h2><p>Agreement terms are recorded; a connection is successful only after both agents confirm client contact.</p></div></div>
            <div className="dashboard-list">{collaborations.map((item) => <div className="dashboard-row dashboard-row-wrap" key={item.id}><div><strong>{item.property?.title || "Property collaboration"} · {item.other_agent}</strong><span>{item.status} · commission {item.agreement?.commission_value}{item.agreement?.commission_type === "percent" ? "%" : " ₦"} · agreement {item.agreement?.status}</span></div><div className="dashboard-row-actions">
              {item.incoming && item.status === "pending" && <>{dashboard.agent.collaboration_enabled && <button className="btn btn-small" disabled={busy} onClick={() => void respondCollaboration(item.id, true)}>Accept terms</button>}<button className="btn btn-outline btn-small" disabled={busy} onClick={() => void respondCollaboration(item.id, false)}>Decline</button></>}
              {item.connection?.status === "pending" && !item.connection.agent_confirmed && <button className="btn btn-small" disabled={busy} onClick={() => void confirmConnection(item.connection!.id)}>Confirm client contact</button>}
              {item.connection?.status === "successful" && <span className="notice">Connection successful</span>}
            </div></div>)}{!collaborations.length && <p className="muted">No collaboration requests yet.</p>}</div>
          </section>

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">SUBSCRIPTIONS & PALMPAY</span><h2>Choose a monthly plan</h2><p>Pay manually through PalmPay, submit your receipt and wait for administrator approval.</p></div></div>
            <div className="opay-instructions"><strong>Payment instructions</strong><p>{opayInstructions || "The administrator has not configured payment instructions yet."}</p><small>Confirm the recipient details before paying. Subscription starts after administrator approval.</small></div>
            <form className="form dashboard-form" onSubmit={submitPayment}>
              <div className="form-grid"><label className="input-label">Plan<select value={plan} onChange={(event) => setPlan(event.target.value)}><option value="pro">Pro — ₦5,000/month</option><option value="premium">Premium — ₦10,000/month</option></select></label><label className="input-label">PalmPay transaction reference<input required minLength={3} maxLength={120} value={paymentReference} onChange={(event) => setPaymentReference(event.target.value)} /></label></div>
              <label className="input-label">Receipt (JPG, PNG, WEBP or PDF, up to 5 MB)<input required type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={setReceiptFile} /></label>
              <button className="btn" disabled={busy}>Submit payment for review</button>
            </form>
            <h3 className="dashboard-subheading">Payment history</h3>
            <div className="dashboard-list">{payments.map((payment) => <div className="dashboard-row" key={payment.id}><div><strong>{payment.plan} · {money(payment.amount)}</strong><span>Reference {payment.payment_reference} · {new Date(payment.created_at).toLocaleDateString()}</span></div><span className={`admin-status status-${payment.status}`}>{payment.status}{payment.admin_note ? ` · ${payment.admin_note}` : ""}</span></div>)}
              {!payments.length && <p className="muted">No payment submissions yet.</p>}</div>
            <h3 className="dashboard-subheading">Subscription history and expiry</h3>
            <div className="dashboard-list">{subscriptions.map((subscription) => <div className="dashboard-row" key={subscription.id}><div><strong>{subscription.plan} · {subscription.status}</strong><span>{subscription.source} · started {new Date(subscription.starts_at).toLocaleDateString()}</span></div><span>Expires {new Date(subscription.expires_at).toLocaleDateString()}</span></div>)}
              {!subscriptions.length && <p className="muted">No subscriptions yet.</p>}</div>
          </section>

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">AGENT REFERRALS</span><h2>Share your referral code</h2><p>Five successful referrals earn one free Pro month; ten earn one free Premium month.</p></div></div>
            <div className="referral-code"><strong>{referrals?.referral_code || dashboard.agent.referral_code}</strong><button className="btn btn-outline btn-small" onClick={() => void navigator.clipboard.writeText(`${window.location.origin}/auth?mode=register&ref=${referrals?.referral_code || dashboard.agent.referral_code}`)}>Copy invite link</button></div>
            <p className="muted">A referral is successful after the agent completes WhatsApp setup and gets five distinct properties approved.</p>
            <div className="dashboard-list">{referrals?.referrals.map((referral, index) => <div className="dashboard-row" key={`${referral.agent_name}-${index}`}><strong>{referral.agent_name}</strong><span>{referral.status}{referral.qualified_at ? ` · qualified ${new Date(referral.qualified_at).toLocaleDateString()}` : ""}</span></div>)}
              {!referrals?.referrals.length && <p className="muted">No referrals yet.</p>}
              {referrals?.rewards.map((reward) => <div className="dashboard-row" key={reward.milestone}><strong>{reward.milestone} referrals — {reward.plan} month awarded</strong><span>{new Date(reward.created_at).toLocaleDateString()}</span></div>)}</div>
          </section>

          <section className="panel dashboard-panel">
            <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">NOTIFICATIONS</span><h2>Property match activity</h2><p>{dashboard.unread_notifications} unread notifications.</p></div></div>
            <div className="dashboard-list">{notifications.map((notification) => <button className={`dashboard-row notification-row ${notification.read ? "" : "unread"}`} key={notification.id} onClick={() => void markRead(notification)}><strong>{notification.message}</strong><span>{new Date(notification.created_at).toLocaleString()}</span></button>)}
              {!notifications.length && <p className="muted">No notifications yet.</p>}</div>
          </section>
        </>}
      </main>
    </>
  );
}
