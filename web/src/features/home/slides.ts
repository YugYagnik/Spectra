import iceUrl from "../../assets/illustrations/icy-moon.svg";
import marsUrl from "../../assets/illustrations/mars.svg";
import moonUrl from "../../assets/illustrations/moon.svg";
import spectrumUrl from "../../assets/illustrations/spectrum.svg";
import { ROUTES } from "../../routes";

export interface Slide {
  id: string;
  eyebrow: string;
  title: string;
  body: string;
  cta: { label: string; to: string };
  image: string;
  alt: string;
}

export const SLIDES: Slide[] = [
  {
    id: "spectrum",
    eyebrow: "Analyse · Reflectance spectrum",
    title: "Read what reflected light says about a surface",
    body: "Upload a reflectance spectrum, check it, and rank how closely it resembles USGS laboratory reference spectra. Every result states its method, units and limitations.",
    cta: { label: "Analyse a spectrum", to: ROUTES.spectrum },
    image: marsUrl,
    alt: "Illustration of a reddish, Mars-like planet with dark surface markings and a bright polar cap.",
  },
  {
    id: "photograph",
    eyebrow: "Analyse · Planetary photograph",
    title: "Look closely at a planetary photograph",
    body: "Inspect brightness, colour balance and exposure in an ordinary colour image, with a clear explanation of what a photograph can and cannot tell you.",
    cta: { label: "Inspect a photograph", to: ROUTES.photograph },
    image: moonUrl,
    alt: "Illustration of a grey, cratered Moon-like body, half lit by the Sun.",
  },
  {
    id: "explore",
    eyebrow: "Explore · Reference library",
    title: "Laboratory spectra with documented provenance",
    body: "Browse the eight Beckman reference spectra Spectra compares against: sample identifiers, instrument, wavelength coverage and the caveats that come with each one.",
    cta: { label: "Explore the library", to: ROUTES.explore },
    image: spectrumUrl,
    alt: "Illustration of two overlapping reflectance curves with absorption dips, in blue and amber.",
  },
  {
    id: "learn",
    eyebrow: "Learn · Methods and sources",
    title: "Evidence, not proof",
    body: "Learn how absorption features arise, how spectral matching works, and why a close numerical match is a candidate rather than an identification.",
    cta: { label: "Learn the methods", to: ROUTES.learn },
    image: iceUrl,
    alt: "Illustration of an icy moon crossed by reddish lineae, with a gas giant faint in the background.",
  },
];

/** Automatic advance interval for the hero carousel. */
export const SLIDE_INTERVAL_MS = 30_000;
