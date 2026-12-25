import {
  ArrowRight,
  Box,
  Camera,
  Download,
  SlidersHorizontal,
  Sparkles,
  Upload,
} from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

const steps = [
  { icon: Upload, title: "Upload", text: "Drop in a GLB or GLTF model file." },
  { icon: Sparkles, title: "Auto-prepare", text: "Scale, centering, and camera framing handled for you." },
  { icon: SlidersHorizontal, title: "Pick a preset", text: "Studio lighting and multi-angle camera setups, ready made." },
  { icon: Camera, title: "Render", text: "Clean product images generated in the cloud with Eevee." },
  { icon: Download, title: "Download", text: "Production-ready images, straight to your store or deck." },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-white text-neutral-950 antialiased">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <span className="flex items-center gap-2">
          <span className="flex size-8 items-center justify-center rounded-lg bg-neutral-950 text-white">
            <Box className="size-4" />
          </span>
          <span className="text-sm font-semibold tracking-tight">Renderly</span>
        </span>
        <nav className="flex items-center gap-2 text-sm">
          <Link
            href="#how-it-works"
            className="rounded-md px-3 py-2 text-neutral-600 hover:text-neutral-950"
          >
            How it works
          </Link>
          <Button asChild size="sm">
            <Link href="/dashboard">
              Open dashboard
              <ArrowRight />
            </Link>
          </Button>
        </nav>
      </header>

      <main>
        <section className="mx-auto grid w-full max-w-6xl gap-12 px-6 pt-16 pb-20 md:grid-cols-2 md:items-center">
          <div className="space-y-6">
            <p className="text-sm font-medium text-neutral-500">
              Product images from 3D models — no Blender required
            </p>
            <h1 className="text-4xl leading-tight font-semibold tracking-tight md:text-5xl">
              Upload a model. Download a product photo.
            </h1>
            <p className="max-w-md text-base text-neutral-600">
              Renderly prepares your scene automatically and renders clean,
              studio-style images in the cloud. Built for sellers and teams who
              have models, not 3D artists.
            </p>
            <div className="flex gap-3">
              <Button asChild>
                <Link href="/dashboard">
                  Open dashboard
                  <ArrowRight />
                </Link>
              </Button>
              <Button asChild variant="outline">
                <Link href="#how-it-works">How it works</Link>
              </Button>
            </div>
            <p className="text-xs text-neutral-500">
              Stage 1 foundation build — uploading and rendering arrive in
              Stages 2–5.
            </p>
          </div>

          {/* Schematic preview panel (not a product screenshot). */}
          <div
            aria-hidden="true"
            className="rounded-2xl border border-neutral-200 bg-neutral-950 p-6 text-white shadow-xl"
          >
            <div className="flex items-center justify-between text-xs text-white/60">
              <span>workspace</span>
              <span>preview schematic</span>
            </div>
            <div className="mt-6 flex h-48 items-center justify-center rounded-xl bg-gradient-to-br from-neutral-800 to-neutral-900">
              <Box className="size-14 text-white/80" strokeWidth={1.25} />
            </div>
            <div className="mt-4 grid grid-cols-3 gap-2 text-center text-xs text-white/60">
              <span className="rounded-md bg-white/5 py-2">model.glb</span>
              <span className="rounded-md bg-white/5 py-2">preset: studio</span>
              <span className="rounded-md bg-white/5 py-2">eevee · 4 angles</span>
            </div>
          </div>
        </section>

        <section id="how-it-works" className="border-t border-neutral-100 bg-neutral-50">
          <div className="mx-auto w-full max-w-6xl px-6 py-16">
            <h2 className="text-2xl font-semibold tracking-tight">How it works</h2>
            <ol className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-5">
              {steps.map(({ icon: Icon, title, text }, index) => (
                <li key={title} className="space-y-2">
                  <span className="flex size-9 items-center justify-center rounded-lg bg-white shadow-sm">
                    <Icon className="size-4 text-neutral-700" />
                  </span>
                  <p className="text-sm font-medium">
                    {index + 1}. {title}
                  </p>
                  <p className="text-sm text-neutral-600">{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer className="border-t border-neutral-100">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-6 text-xs text-neutral-500">
          <span>Renderly — upload · prepare · preset · render · download</span>
          <span>GLB / GLTF · Eevee</span>
        </div>
      </footer>
    </div>
  );
}
