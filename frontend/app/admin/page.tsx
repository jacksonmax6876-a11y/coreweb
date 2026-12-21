"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type Session = { access_token: string; user: { full_name: string; role: string } };
type Listing = {
  id: number; title: string; category: string; property_type: string; price: number;
  city: string; state: string; status: string; source_name: string; agent_name: string | null;
  owner_agent_id: number | null; featured: boolean;
};
type Dashboard = {
  users: number; agents: number; properties: number; pending_properties: number;
  enquiries: number; sources: number;
  recent_users: Array<{ id: number; full_name: string; email: string; role: string; created_at: string }>;
};
type AgentRecord = {
  id: number; full_name: string; email: string; phone: string | null; agency_name: string | null;
  verification_status: string; approved_properties: number; search_access_override: boolean;
  search_unlocked: boolean; referral_code: string;
};
type PaymentRecord = {
  id: number; agent_name: string; email: string; plan: string; amount: number; payment_reference: string;
  status: string; admin_note: string; created_at: string;
};
type SubscriptionRecord = {
  id: number; agent_name: string; plan: string; source: string; status: string; starts_at: string; expires_at: string;
};
type ReferralRecord = {
  id: number; referrer: string; referred_agent: string; status: string; created_at: string; qualified_at: string | null;
};
type CollaborationRecord = {
  id: number; match_id: number; requester_agent_id: number; recipient_agent_id: number; status: string;
  created_at: string; agreement: { commission_type: string; commission_value: number; status: string } | null;
};
type Analytics = Record<string, number>;

const number = (value: number) => new Intl.NumberFormat("en-NG").format(value);
const label = (value: string) => value.replaceAll("_", " ");

export default function AdminDashboard() {
  const [session, setSession] = useState<Session | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [analytics, setAnalytics] = useState<Analytics>({});
  const [agents, setAgents] = useState<AgentRecord[]>([]);
  const [listings, setListings] = useState<Listing[]>([]);
  const [payments, setPayments] = useState<PaymentRecord[]>([]);
  const [subscriptions, setSubscriptions] = useState<SubscriptionRecord[]>([]);
  const [referrals, setReferrals] = useState<ReferralRecord[]>([]);
  const [collaborations, setCollaborations] = useState<CollaborationRecord[]>([]);
  const [paymentInstructions, setPaymentInstructions] = useState("");
  const [filter, setFilter] = useState("awaiting_confirmation");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const call = useCallback(async <T,>(path: string, token: string, options?: RequestInit): Promise<T> => {
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: { ...(options?.headers || {}), Authorization: `Bearer ${token}` },
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The request could not be completed.");
    return data as T;
  }, []);

  const loadData = useCallback(async (token: string, listingFilter: string) => {
    setError("");
    const [summary, propertyData, agentData, paymentData, subscriptionData, referralData, collaborationData, analyticsData, settingsData] = await Promise.all([
      call<Dashboard>("/api/admin/dashboard", token),
      call<Listing[]>(`/api/admin/properties?limit=100${listingFilter ? `&status=${listingFilter}` : ""}`, token),
      call<AgentRecord[]>("/api/admin/agents", token),
      call<PaymentRecord[]>("/api/admin/payments", token),
      call<SubscriptionRecord[]>("/api/admin/subscriptions", token),
      call<ReferralRecord[]>("/api/admin/referrals", token),
      call<CollaborationRecord[]>("/api/admin/collaborations", token),
      call<Analytics>("/api/admin/analytics", token),
      call<{ payment_instructions: string }>("/api/admin/settings", token),
    ]);
    setDashboard(summary);
    setListings(propertyData);
    setAgents(agentData);
    setPayments(paymentData);
    setSubscriptions(subscriptionData);
    setReferrals(referralData);
    setCollaborations(collaborationData);
    setAnalytics(analyticsData);
    setPaymentInstructions(settingsData.payment_instructions);
  }, [call]);

  useEffect(() => {
    const saved = window.localStorage.getItem("propulse.auth");
    if (!saved) {
      window.location.assign("/auth?next=%2Fadmin");
      return;
    }
    let active = true;
    async function authenticate() {
      try {
        const stored = JSON.parse(saved) as Session;
        const response = await fetch(`${API}/api/auth/me`, { headers: { Authorization: `Bearer ${stored.access_token}` } });
        if (!response.ok) {
          window.localStorage.removeItem("propulse.auth");
          window.location.assign("/auth?next=%2Fadmin");
          return;
        }
        const user = await response.json() as { role: string; full_name: string };
        if (user.role !== "admin") {
          setError("Administrator access is required.");
          setLoading(false);
          return;
        }
        const authenticated = { ...stored, user };
        window.localStorage.setItem("propulse.auth", JSON.stringify(authenticated));
        if (active) {
          setSession(authenticated);
          await loadData(authenticated.access_token, filter);
        }
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : "Could not authenticate as administrator.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void authenticate();
    return () => { active = false; };
  }, [filter, loadData]);

  async function runAction(key: string, action: () => Promise<unknown>, message: string) {
    if (!session) return;
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await action();
      await loadData(session.access_token, filter);
      setNotice(message);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The requested change could not be saved.");
    } finally {
      setBusy(null);
    }
  }

  async function updatePropertyStatus(id: number, status: "active" | "rejected") {
    if (!session) return;
    await runAction(`property-${id}`, () => call(`/api/admin/properties/${id}/status`, session.access_token, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    }), status === "active" ? "Property approved and available to agents." : "Property rejected.");
  }

  async function featureProperty(listing: Listing) {
    if (!session) return;
    await runAction(`feature-${listing.id}`, () => call(`/api/admin/properties/${listing.id}/featured`, session.access_token, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ featured: !listing.featured }),
    }), listing.featured ? "Featured placement removed." : "Property featured.");
  }

  async function reviewPayment(payment: PaymentRecord, approved: boolean) {
    if (!session) return;
    await runAction(`payment-${payment.id}`, () => call(`/api/admin/payments/${payment.id}/review`, session.access_token, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ approved, admin_note: approved ? "Payment verified" : "Receipt/payment not verified" }),
    }), approved ? "Payment approved and subscription activated." : "Payment rejected.");
  }

  async function verifyAgent(agent: AgentRecord, verification_status: "verified" | "suspended" | "unverified") {
    if (!session) return;
    await runAction(`agent-${agent.id}`, () => call(`/api/admin/agents/${agent.id}/verification`, session.access_token, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verification_status }),
    }), `Agent marked ${label(verification_status)}.`);
  }

  async function setAgentSearchAccess(agent: AgentRecord, enabled: boolean) {
    if (!session) return;
    await runAction(`agent-${agent.id}`, () => call(`/api/admin/agents/${agent.id}/search-access`, session.access_token, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled }),
    }), enabled ? "Early search access granted." : "Early search access revoked.");
  }

  async function updateSubscription(subscription: SubscriptionRecord, status: "active" | "cancelled" | "expired") {
    if (!session) return;
    const expires = new Date(subscription.expires_at);
    if (status === "active") expires.setMonth(expires.getMonth() + 1);
    await runAction(`subscription-${subscription.id}`, () => call(`/api/admin/subscriptions/${subscription.id}`, session.access_token, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, expires_at: status === "active" ? expires.toISOString() : undefined }),
    }), status === "active" ? "Subscription expiry extended by one month." : `Subscription ${status}.`);
  }

  async function savePaymentInstructions(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session) return;
    await runAction("settings", () => call("/api/admin/settings", session.access_token, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ payment_instructions: paymentInstructions }),
    }), "Payment instructions saved.");
  }

  async function viewReceipt(paymentId: number) {
    if (!session) return;
    try {
      const response = await fetch(`${API}/api/admin/payments/${paymentId}/receipt`, {
        headers: { Authorization: `Bearer ${session.access_token}` },
      });
      if (!response.ok) throw new Error("Could not retrieve this private receipt.");
      const url = URL.createObjectURL(await response.blob());
      window.open(url, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not open this receipt.");
    }
  }

  function signOut() {
    window.localStorage.removeItem("propulse.auth");
    window.location.assign("/");
  }

  const statCards = [
    ["Agents", analytics.agents ?? dashboard?.agents ?? 0],
    ["Approved properties", analytics.properties_approved ?? 0],
    ["Pending payments", analytics.payments_pending ?? 0],
    ["Active subscriptions", analytics.active_subscriptions ?? 0],
    ["Successful matches", analytics.matches ?? 0],
    ["Successful connections", analytics.successful_connections ?? 0],
    ["Successful referrals", analytics.referrals_successful ?? 0],
    ["Enquiries", analytics.enquiries ?? dashboard?.enquiries ?? 0],
  ];

  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <Link className="admin-brand" href="/">COREWEB <span>PROPULSE</span></Link>
        <div className="admin-nav-caption">NETWORK ADMIN</div>
        <Link className="admin-nav-item admin-marketplace-link" href="/"><span aria-hidden="true">⌂</span>Marketplace<span className="admin-nav-external" aria-hidden="true">↗</span></Link>
        {[["overview", "Overview"], ["agents", "Agents"], ["properties", "Properties"], ["payments", "Payments"], ["subscriptions", "Subscriptions"], ["referrals", "Referrals"], ["collaborations", "Collaborations"], ["settings", "Payment setup"]].map(([id, title]) =>
          <a className="admin-nav-item" href={`#${id}`} key={id}>{title}</a>
        )}
        <div className="admin-side-bottom"><div className="admin-user-mark">{session?.user.full_name.slice(0, 1).toUpperCase() || "A"}</div><div className="admin-user-detail"><strong>{session?.user.full_name || "Administrator"}</strong><span>Administrator</span></div><button onClick={signOut} aria-label="Sign out">↗</button></div>
      </aside>

      <main className="admin-main">
        <header className="admin-topbar"><div><span>COREWEB /</span> ADMINISTRATION</div><div className="admin-top-actions"><Link href="/">Marketplace ↗</Link><button onClick={signOut}>Sign out</button></div></header>
        <section id="overview" className="admin-content">
          <div className="admin-page-heading"><div><div className="eyebrow eyebrow-dark">ONE NETWORK. MORE PROPERTY OPPORTUNITIES.</div><h1>Platform operations</h1><p>Review the agent network, property activity and subscriptions.</p></div><div className="admin-date">{new Intl.DateTimeFormat("en", { dateStyle: "long" }).format(new Date())}</div></div>
          {error && <div className="form-error admin-error" role="alert">{error}</div>}
          {notice && <div className="notice admin-error" role="status">{notice}</div>}
          {loading && <p className="muted">Loading dashboard…</p>}
          {dashboard && <>
            <div className="admin-stats admin-stats-expanded">
              {statCards.map(([title, value]) => <article key={title}><span>{title}</span><strong>{number(Number(value))}</strong></article>)}
            </div>

            <section id="agents" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">AGENT NETWORK</span><h2>Agents</h2><p>Search normally requires five approved properties. You can grant early access; WhatsApp setup remains required.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>AGENT</th><th>WHATSAPP</th><th>APPROVED PROPERTIES</th><th>STATUS</th><th>ACCESS</th></tr></thead><tbody>
                {agents.map((agent) => <tr key={agent.id}><td><strong>{agent.full_name}</strong><span>{agent.email}{agent.agency_name ? ` · ${agent.agency_name}` : ""}</span></td><td>{agent.phone || "Setup required"}</td><td>{agent.approved_properties}/5 {agent.search_access_override ? "· Admin override" : agent.search_unlocked ? "· Search unlocked" : ""}</td><td><span className={`admin-status status-${agent.verification_status}`}>{label(agent.verification_status)}</span></td><td className="admin-actions">{agent.verification_status === "suspended" ? <button disabled={busy === `agent-${agent.id}`} onClick={() => void verifyAgent(agent, "unverified")}>Restore</button> : <button disabled={busy === `agent-${agent.id}`} onClick={() => void verifyAgent(agent, "suspended")}>Suspend</button>}<button disabled={busy === `agent-${agent.id}`} onClick={() => void verifyAgent(agent, "verified")}>Verify</button><button disabled={busy === `agent-${agent.id}`} onClick={() => void setAgentSearchAccess(agent, !agent.search_access_override)}>{agent.search_access_override ? "Revoke search" : "Grant search"}</button></td></tr>)}
                {!agents.length && <tr><td className="admin-empty" colSpan={5}>No agent accounts yet.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="properties" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">PROPERTY REVIEW</span><h2>Properties</h2><p>Only administrator-approved, distinct properties count toward agent search access.</p></div><label className="admin-filter"><span>Show</span><select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="awaiting_confirmation">Needs review</option><option value="">All properties</option><option value="active">Approved</option><option value="rejected">Rejected</option></select></label></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>PROPERTY</th><th>LOCATION</th><th>PRICE</th><th>STATUS</th><th>ACTION</th></tr></thead><tbody>
                {listings.map((listing) => <tr key={listing.id}><td><strong>{listing.title}</strong><span>#{listing.id} · {listing.agent_name || listing.source_name}</span></td><td>{listing.city}, {listing.state}</td><td>₦{number(Number(listing.price))}{listing.category === "rent" ? " / yr" : ""}</td><td><span className={`admin-status status-${listing.status}`}>{label(listing.status)}</span>{listing.featured ? <span className="admin-status status-active">Featured</span> : null}</td><td className="admin-actions">{listing.status === "awaiting_confirmation" ? <><button disabled={busy === `property-${listing.id}`} onClick={() => void updatePropertyStatus(listing.id, "active")}>Approve</button><button className="reject" disabled={busy === `property-${listing.id}`} onClick={() => void updatePropertyStatus(listing.id, "rejected")}>Reject</button></> : <><button disabled={busy === `feature-${listing.id}` || listing.status !== "active"} onClick={() => void featureProperty(listing)}>{listing.featured ? "Unfeature" : "Feature"}</button>{listing.status === "rejected" && <button onClick={() => void updatePropertyStatus(listing.id, "active")}>Approve</button>}</>}</td></tr>)}
                {!listings.length && <tr><td className="admin-empty" colSpan={5}>No properties in this view.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="payments" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">PAYMENT REVIEW</span><h2>Manual PalmPay submissions</h2><p>Inspect privately uploaded receipts before approving a monthly subscription.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>AGENT</th><th>PLAN / AMOUNT</th><th>REFERENCE</th><th>STATUS</th><th>ACTION</th></tr></thead><tbody>
                {payments.map((payment) => <tr key={payment.id}><td><strong>{payment.agent_name}</strong><span>{payment.email}</span></td><td>{label(payment.plan)} · ₦{number(payment.amount)}</td><td>{payment.payment_reference}</td><td><span className={`admin-status status-${payment.status}`}>{label(payment.status)}</span></td><td className="admin-actions"><button onClick={() => void viewReceipt(payment.id)}>View receipt</button>{payment.status === "pending" && <><button disabled={busy === `payment-${payment.id}`} onClick={() => void reviewPayment(payment, true)}>Approve</button><button className="reject" disabled={busy === `payment-${payment.id}`} onClick={() => void reviewPayment(payment, false)}>Reject</button></>}</td></tr>)}
                {!payments.length && <tr><td className="admin-empty" colSpan={5}>No payment submissions yet.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="subscriptions" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">ACCESS & EXPIRY</span><h2>Subscriptions</h2><p>Approved payments and referral rewards create subscription periods; expired access is closed automatically.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>AGENT</th><th>PLAN</th><th>SOURCE</th><th>STATUS</th><th>EXPIRES</th><th>ACTION</th></tr></thead><tbody>
                {subscriptions.map((subscription) => <tr key={subscription.id}><td>{subscription.agent_name}</td><td>{label(subscription.plan)}</td><td>{label(subscription.source)}</td><td><span className={`admin-status status-${subscription.status}`}>{label(subscription.status)}</span></td><td>{new Date(subscription.expires_at).toLocaleDateString()}</td><td className="admin-actions">{subscription.status !== "cancelled" && <><button disabled={busy === `subscription-${subscription.id}`} onClick={() => void updateSubscription(subscription, "active")}>Extend 1 month</button><button className="reject" disabled={busy === `subscription-${subscription.id}`} onClick={() => void updateSubscription(subscription, "cancelled")}>Cancel</button></>}</td></tr>)}
                {!subscriptions.length && <tr><td className="admin-empty" colSpan={6}>No subscription records yet.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="referrals" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">AGENT GROWTH</span><h2>Referrals</h2><p>Successful referrals require five distinct administrator-approved properties.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>REFERRER</th><th>REFERRED AGENT</th><th>STATUS</th><th>CREATED</th><th>QUALIFIED</th></tr></thead><tbody>
                {referrals.map((referral) => <tr key={referral.id}><td>{referral.referrer}</td><td>{referral.referred_agent}</td><td>{label(referral.status)}</td><td>{new Date(referral.created_at).toLocaleDateString()}</td><td>{referral.qualified_at ? new Date(referral.qualified_at).toLocaleDateString() : "—"}</td></tr>)}
                {!referrals.length && <tr><td className="admin-empty" colSpan={5}>No referrals recorded yet.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="collaborations" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">AGENT COLLABORATION</span><h2>Collaboration and commission records</h2><p>Successful connections require confirmation by both agents.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>REQUEST</th><th>AGENT IDS</th><th>STATUS</th><th>COMMISSION</th><th>CREATED</th></tr></thead><tbody>
                {collaborations.map((item) => <tr key={item.id}><td>#{item.id} · Match #{item.match_id}</td><td>{item.requester_agent_id} ↔ {item.recipient_agent_id}</td><td>{label(item.status)}</td><td>{item.agreement ? `${item.agreement.commission_value}${item.agreement.commission_type === "percent" ? "%" : " ₦"} · ${label(item.agreement.status)}` : "No agreement"}</td><td>{new Date(item.created_at).toLocaleDateString()}</td></tr>)}
                {!collaborations.length && <tr><td className="admin-empty" colSpan={5}>No collaboration requests yet.</td></tr>}
              </tbody></table></div>
            </section>

            <section id="settings" className="admin-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">PAYMENT SETUP</span><h2>Payment instructions</h2><p>These details appear to agents before they submit payment receipts.</p></div></div>
              <form className="form dashboard-form" onSubmit={savePaymentInstructions}><label className="input-label">PalmPay recipient instructions<textarea required minLength={8} maxLength={500} rows={3} value={paymentInstructions} onChange={(event) => setPaymentInstructions(event.target.value)} /></label><button className="btn" disabled={busy === "settings"}>Save payment details</button></form>
            </section>

            <section className="admin-panel accounts-panel">
              <div className="admin-panel-heading"><div><span className="eyebrow eyebrow-dark">COMMUNITY</span><h2>Recently registered accounts</h2><p>Administrator and agent accounts.</p></div></div>
              <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>NAME</th><th>EMAIL</th><th>ACCOUNT TYPE</th><th>JOINED</th></tr></thead><tbody>
                {dashboard.recent_users.map((user) => <tr key={user.id}><td><strong>{user.full_name}</strong></td><td>{user.email}</td><td><span className={`admin-status role-${user.role}`}>{label(user.role)}</span></td><td>{new Intl.DateTimeFormat("en", { dateStyle: "medium" }).format(new Date(user.created_at))}</td></tr>)}
                {!dashboard.recent_users.length && <tr><td className="admin-empty" colSpan={4}>No accounts registered yet.</td></tr>}
              </tbody></table></div>
            </section>
          </>}
        </section>
      </main>
    </div>
  );
}
