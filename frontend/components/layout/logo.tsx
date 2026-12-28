import Image from "next/image";

import { cn } from "cn";

interface LogoProps {
  className?: string;
}

/** PersonaRAG brand logo (the PNG already includes the wordmark). */
export function Logo({ className }: LogoProps) {
  return (
    <Image
      src="/personaRag_Logo.png"
      alt="PersonaRAG"
      width={340}
      height={235}
      className={cn("h-9 w-auto object-contain", className)}
    />
  );
}
