import "./globals.css";
import PwaRegistration from "./PwaRegistration";
import GoBackButton from "./GoBackButton";

export const metadata = {
  title: "COREWEB PROPULSE NG — One Network. More Property Opportunities.",
  description: "A real estate agent network for approved property listings, client matching and collaboration across Nigeria.",
  manifest: "/manifest.webmanifest",
  icons: {
    icon: [
      { url: "/icons/propulse-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/propulse-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: "/icons/propulse-192.png",
  },
};

export const viewport = {
  themeColor: "#0e171b",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><PwaRegistration /><GoBackButton />{children}</body></html>;
}
