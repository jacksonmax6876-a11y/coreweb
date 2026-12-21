"use client";

import { useState } from "react";

export default function SharePropertyButtons({ title }: { title: string }) {
  const [message, setMessage] = useState("");

  function shareOnWhatsApp(event: React.MouseEvent<HTMLAnchorElement>) {
    event.preventDefault();
    const text = `${title}\n${window.location.href}`;
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener,noreferrer");
  };

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setMessage("Property link copied.");
    } catch {
      setMessage("Could not copy the link. Copy the page address from your browser.");
    }
  }

  return (
    <div className="share-actions">
      <a className="btn btn-small" href="https://wa.me/" onClick={shareOnWhatsApp}>Share on WhatsApp</a>
      <button className="btn btn-outline btn-small" type="button" onClick={() => void copyLink()}>Copy link</button>
      {message && <span className="share-status" role="status">{message}</span>}
    </div>
  );
}
