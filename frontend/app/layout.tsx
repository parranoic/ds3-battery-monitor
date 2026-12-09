import type { Metadata, Viewport } from 'next'
import './globals.css'

export const metadata: Metadata = {
  title: 'DS3 Battery Monitor',
  description: 'A compact, open-source battery monitor for DualShock 3 controllers.',
}
export const viewport: Viewport = { colorScheme: 'dark light', themeColor: '#1b1e23' }

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en" className="bg-background"><body className="font-sans antialiased">{children}</body></html>
}
