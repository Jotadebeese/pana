import type { Metadata } from 'next';
import { Inter, Plus_Jakarta_Sans } from 'next/font/google';
import './globals.css';

const inter = Inter({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
  variable: '--font-inter',
  display: 'swap',
});

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ['latin'],
  weight: ['500', '600', '700'],
  variable: '--font-jakarta',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'Feline Atlas — Calm, Clear Health Guide for Cat Parents',
  description:
    'Interactive cat body map, quick symptom triage, visual pain check, and daily water calculator designed to be understood in seconds.',
};

// Warm light mode is the default for calm readability; dark mode activates only if the user explicitly picks it.
const COLOR_SCHEME_INIT_SCRIPT = `(function(){try{var s=localStorage.getItem("feline-atlas-theme");var isDark=s==="dark";var r=document.documentElement;r.classList.toggle("dark",isDark);var m=document.querySelector('meta[name="color-scheme"]');if(m)m.content=isDark?"dark":"light";}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${plusJakarta.variable}`}
      suppressHydrationWarning
    >
      <head>
        <meta name="color-scheme" content="light" />
        <script dangerouslySetInnerHTML={{ __html: COLOR_SCHEME_INIT_SCRIPT }} />
      </head>
      <body className="antialiased selection:bg-[#C85A28]/15 selection:text-[#1C1917] dark:selection:bg-[#E07A47]/25 dark:selection:text-[#F5F2EC]">
        {children}
      </body>
    </html>
  );
}
