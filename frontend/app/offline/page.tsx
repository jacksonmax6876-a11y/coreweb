import Link from "next/link";

export default function OfflinePage() {
  return (
    <main className="container section">
      <div className="panel agent-gate">
        <div className="eyebrow eyebrow-dark">OFFLINE</div>
        <h1>Reconnect to continue.</h1>
        <p className="muted">COREWEB PROPULSE NG needs an internet connection to refresh properties, matches and account information.</p>
        <Link className="btn" href="/">Return to Propulse</Link>
      </div>
    </main>
  );
}
