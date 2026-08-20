import Link from "next/link";
import { ArrowRight, Database, Languages, ScanText, Shield, Sparkles, Users } from "lucide-react";

import { AnimatedBackground } from "@/components/ui/AnimatedBackground";
import { KaithiHeroPanel } from "@/components/ui/KaithiHeroPanel";
import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/Button";

const features = [
  {
    icon: ScanText,
    title: "Kaithi OCR",
    description: "Extract text from historical Kaithi manuscript images with AI-powered recognition.",
    color: "from-indigo-500 to-violet-500",
  },
  {
    icon: Languages,
    title: "Hindi Translation",
    description: "Translate Kaithi script to modern Hindi with transliteration assistance built in.",
    color: "from-violet-500 to-purple-500",
  },
  {
    icon: Database,
    title: "Dataset Pipeline",
    description: "Contribute verified Kaithi–Hindi pairs to train and improve the model over time.",
    color: "from-cyan-500 to-indigo-500",
  },
  {
    icon: Shield,
    title: "Role-Based Access",
    description: "Separate user and admin workflows with secure authentication and review gates.",
    color: "from-emerald-500 to-teal-500",
  },
];

export default function HomePage() {
  return (
    <div className="relative flex min-h-full flex-col">
      <AnimatedBackground variant="hero" />

      <Navbar
        actions={
          <>
            <Link href="/login">
              <Button variant="ghost" size="sm">
                Login
              </Button>
            </Link>
            <Link href="/signup">
              <Button size="sm" className="btn-glow">
                Sign up
              </Button>
            </Link>
          </>
        }
      />

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-12 sm:px-6 lg:py-20">
        <div className="grid items-center gap-12 lg:grid-cols-2 lg:gap-16">
          <div className="animate-fade-in-up">
            <p className="mb-4 inline-flex items-center gap-2 rounded-full border border-indigo-200/60 bg-indigo-50/80 px-4 py-1.5 text-sm font-medium text-indigo-700 backdrop-blur-sm dark:border-indigo-500/30 dark:bg-indigo-950/40 dark:text-indigo-300">
              <Sparkles className="h-4 w-4" />
              AI for endangered scripts
            </p>

            <h1 className="text-4xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-5xl lg:text-6xl">
              Kaithi to{" "}
              <span className="gradient-text animate-shimmer">Hindi</span>
              <br />
              AI Platform
            </h1>

            <p className="mt-6 max-w-lg text-lg leading-relaxed text-slate-600 dark:text-slate-400">
              Upload Kaithi script documents, run OCR, and translate to Hindi with
              role-based access for contributors and administrators.
            </p>

            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/signup">
                <Button size="lg" className="btn-glow group">
                  Get started
                  <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" />
                </Button>
              </Link>
              <Link href="/login">
                <Button variant="secondary" size="lg">
                  Sign in
                </Button>
              </Link>
            </div>

            <div className="mt-10 flex flex-wrap gap-6 border-t border-slate-200/60 pt-8 dark:border-slate-800/60">
              <div className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
                <Users className="h-4 w-4 text-indigo-500" />
                <span>Open for contributors</span>
              </div>
              <div className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
                <Database className="h-4 w-4 text-violet-500" />
                <span>Community datasets</span>
              </div>
            </div>
          </div>

          <div className="animate-fade-in-up stagger-2">
            <KaithiHeroPanel />
          </div>
        </div>

        <section className="mt-24 animate-fade-in-up stagger-3">
          <div className="mb-10 text-center">
            <h2 className="text-2xl font-bold text-slate-900 dark:text-white sm:text-3xl">
              Everything you need to{" "}
              <span className="gradient-text">preserve & translate</span>
            </h2>
            <p className="mt-3 text-slate-600 dark:text-slate-400">
              A complete workflow from manuscript upload to model-ready training data.
            </p>
          </div>

          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {features.map(({ icon: Icon, title, description, color }, index) => (
              <div
                key={title}
                className={`glass-card card-hover group rounded-2xl p-6 animate-fade-in-up stagger-${index + 1}`}
              >
                <div
                  className={`mb-4 inline-flex rounded-xl bg-gradient-to-br ${color} p-3 text-white shadow-lg transition group-hover:scale-105`}
                >
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="font-semibold text-slate-900 dark:text-white">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
                  {description}
                </p>
              </div>
            ))}
          </div>
        </section>

        <section className="mt-20 animate-fade-in-up stagger-4">
          <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-indigo-600 via-violet-600 to-indigo-700 px-8 py-12 text-center text-white shadow-2xl shadow-indigo-500/25 sm:px-12">
            <div className="absolute inset-0 bg-[radial-gradient(circle_at_30%_50%,rgba(255,255,255,0.1),transparent_50%)]" />
            <div className="relative">
              <h2 className="text-2xl font-bold sm:text-3xl">Ready to contribute?</h2>
              <p className="mx-auto mt-3 max-w-md text-indigo-100">
                Join the platform and help build the largest open Kaithi–Hindi dataset for AI research.
              </p>
              <Link href="/signup" className="mt-6 inline-block">
                <Button
                  size="lg"
                  className="bg-white text-indigo-700 hover:bg-indigo-50 dark:bg-white dark:text-indigo-700 dark:hover:bg-indigo-50"
                >
                  Create free account
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
