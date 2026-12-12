import { cva, type VariantProps } from "class-variance-authority";
import Link from "next/link";
import { AlertTriangle, Inbox as InboxIcon } from "lucide-react";
import { cn } from "@/lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg font-semibold transition-colors disabled:opacity-60 disabled:pointer-events-none min-h-11 px-4 text-sm cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-brand text-white hover:bg-brand-dark",
        accent: "bg-accent text-white hover:bg-[#a54909]",
        outline: "border border-line bg-white text-ink hover:bg-brand-soft",
        ghost: "text-brand hover:bg-brand-soft",
        danger: "border border-red-200 bg-white text-red-700 hover:bg-red-50",
      },
      size: { md: "", lg: "min-h-12 px-6 text-base", sm: "min-h-9 px-3 text-sm" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;
export function Button({ className, variant, size, ...p }: BtnProps) {
  return <button className={cn(button({ variant, size }), className)} {...p} />;
}

export function LinkButton({
  className, variant, size, ...p
}: React.ComponentProps<typeof Link> & VariantProps<typeof button>) {
  return <Link className={cn(button({ variant, size }), className)} {...p} />;
}

export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-xl border border-line bg-white p-4 sm:p-5 shadow-sm", className)} {...p} />;
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4 w-full", className)} aria-hidden />;
}

export function PageSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="space-y-4">
      <Skeleton className="h-8 w-2/3" />
      <Skeleton className="h-40" />
      <Skeleton className="h-24" />
      <Skeleton className="h-24" />
    </div>
  );
}

export function ErrorState({ message, onRetry, title = "Something went wrong", retryLabel = "Try again", children }: {
  message: string; onRetry?: () => void; title?: string; retryLabel?: string; children?: React.ReactNode;
}) {
  return (
    <Card role="alert" className="flex flex-col items-center gap-3 py-10 text-center">
      <AlertTriangle className="h-8 w-8 text-accent" aria-hidden />
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="max-w-md text-sm text-muted">{message}</p>
      {onRetry && <Button onClick={onRetry}>{retryLabel}</Button>}
      {children}
    </Card>
  );
}

export function EmptyState({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <Card className="flex flex-col items-center gap-3 py-12 text-center">
      <InboxIcon className="h-8 w-8 text-brand" aria-hidden />
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="max-w-md text-sm text-muted">{text}</p>
      {children}
    </Card>
  );
}

export function Badge({ className, ...p }: React.HTMLAttributes<HTMLSpanElement>) {
  return <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold", className)} {...p} />;
}

export function SectionTitle({ children, id }: { children: React.ReactNode; id?: string }) {
  return <h2 id={id} className="mb-3 text-lg font-semibold text-ink">{children}</h2>;
}
