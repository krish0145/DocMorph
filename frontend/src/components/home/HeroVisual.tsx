import { motion } from 'framer-motion';
import { ArrowRight, CheckCircle2, FileText, Sparkles } from 'lucide-react';

export function HeroVisual() {
  return (
    <div className="relative mx-auto w-full max-w-md lg:max-w-lg" aria-hidden="true">
      {/* Ambient subtle gradient glow */}
      <div className="pointer-events-none absolute -inset-6 rounded-full bg-gradient-to-tr from-dm-accent/20 via-dm-violet/15 to-transparent blur-3xl" />

      <div className="relative rounded-3xl border border-dm-border bg-dm-card/90 p-5 shadow-glow backdrop-blur">
        {/* Mock window chrome — decorative visual only, not an interactive tool */}
        <div className="mb-4 flex items-center justify-between border-b border-dm-border pb-3">
          <div className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-dm-border" />
            <span className="h-2.5 w-2.5 rounded-full bg-dm-border" />
            <span className="h-2.5 w-2.5 rounded-full bg-dm-border" />
          </div>
          <span className="rounded-full bg-dm-secondary px-2.5 py-0.5 text-[11px] font-medium text-dm-muted">
            Local Pipeline Preview
          </span>
        </div>

        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
          {/* Source document card */}
          <motion.div
            animate={{ y: [0, -4, 0] }}
            transition={{ duration: 4.5, repeat: Infinity, ease: 'easeInOut' }}
            className="rounded-2xl border border-dm-border bg-dm-secondary/80 p-3.5"
          >
            <div className="mb-3 flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-dm-accent/15 text-dm-accent">
                <FileText className="h-3.5 w-3.5" />
              </div>
              <span className="text-[11px] font-semibold text-dm-primary">Input PDF</span>
            </div>
            <div className="space-y-2">
              <div className="h-2 w-4/5 rounded-full bg-dm-border" />
              <div className="h-2 w-full rounded-full bg-dm-accent/40" />
              <div className="h-2 w-3/5 rounded-full bg-dm-border" />
              <div className="h-2 w-2/3 rounded-full bg-dm-violet/35" />
              <div className="h-2 w-4/6 rounded-full bg-dm-border" />
            </div>
          </motion.div>

          {/* Morph connector */}
          <motion.div
            animate={{ scale: [1, 1.08, 1] }}
            transition={{ duration: 2.6, repeat: Infinity, ease: 'easeInOut' }}
            className="flex h-10 w-10 items-center justify-center rounded-full bg-gradient-to-br from-dm-accent to-dm-violet text-white shadow-soft"
          >
            <ArrowRight className="h-4 w-4" />
          </motion.div>

          {/* Output document card */}
          <motion.div
            animate={{ y: [0, 4, 0] }}
            transition={{ duration: 4.5, repeat: Infinity, ease: 'easeInOut', delay: 0.4 }}
            className="rounded-2xl border border-dm-accent/40 bg-dm-secondary/80 p-3.5"
          >
            <div className="mb-3 flex items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-dm-success/15 text-dm-success">
                <Sparkles className="h-3.5 w-3.5" />
              </div>
              <span className="text-[11px] font-semibold text-dm-primary">Output</span>
            </div>
            <div className="space-y-2">
              <div className="h-2 w-4/5 rounded-full bg-dm-border" />
              <div className="h-2 w-full rounded-full bg-dm-success/55" />
              <div className="h-2 w-3/5 rounded-full bg-dm-border" />
              <div className="h-2 w-3/4 rounded-full bg-dm-success/45" />
              <div className="h-2 w-4/6 rounded-full bg-dm-border" />
            </div>
          </motion.div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dm-border bg-dm-bg/70 px-3.5 py-2.5 text-[11px] text-dm-muted">
          <span className="inline-flex items-center gap-1.5 text-dm-primary">
            <CheckCircle2 className="h-3.5 w-3.5 text-dm-success" />
            Zero accounts · Local-first
          </span>
          <span className="font-mono">PDF · DOCX · OCR · IMG</span>
        </div>
      </div>
    </div>
  );
}
