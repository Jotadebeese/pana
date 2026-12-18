import type { Metadata, Viewport } from 'next';
import { Nunito, Pixelify_Sans } from 'next/font/google';
import './globals.css';

const pixelify = Pixelify_Sans({
  subsets: ['latin'],
  weight: ['500', '600', '700'],
  variable: '--font-pixel',
  display: 'swap',
});

const nunito = Nunito({
  subsets: ['latin'],
  weight: ['500', '600', '700', '800'],
  variable: '--font-body',
  display: 'swap',
});

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
  themeColor: '#FFFAF0',
};

export const metadata: Metadata = {
  title: 'Feline Atlas — Cozy Pixel Cat Room & Care Guide',
  description:
    'Mobile-first cozy Japanese pixel cat companion. Raise multiple cats, pixelize your real cat & room, play daily care quests, decode cat mood & pain, and check safe/toxic foods.',
  manifest: '/manifest.json',
  appleWebApp: {
    capable: true,
    statusBarStyle: 'default',
    title: 'Feline Atlas',
  },
  icons: {
    icon: '/icon-192.png',
    apple: '/icon-192.png',
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${pixelify.variable} ${nunito.variable}`}>
      <body className="antialiased selection:bg-[#D96236]/20 selection:text-[#3A261B]">
        {children}
      </body>
    </html>
  );
}
