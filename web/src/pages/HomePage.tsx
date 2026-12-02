import { Link } from "react-router";

import iceUrl from "../assets/illustrations/icy-moon.svg";
import marsUrl from "../assets/illustrations/mars.svg";
import moonUrl from "../assets/illustrations/moon.svg";
import spectrumUrl from "../assets/illustrations/spectrum.svg";
import { HeroCarousel } from "../features/home/HeroCarousel";
import { SLIDES } from "../features/home/slides";
import { ROUTES } from "../routes";

function Feature({ to, image, title, body, cta, size }: {
  to: string; image: string; title: string; body: string; cta: string; size: "major" | "minor";
}) {
  // The whole block is one link: its accessible name is the title plus description.
  return (
    <Link to={to} className={`feature feature--${size}`}>
      <img src={image} alt="" loading="lazy" decoding="async" />
      <h3>{title}</h3>
      <p>{body}</p>
      <span className="go" aria-hidden="true">{cta} →</span>
    </Link>
  );
}

export function HomePage() {
  return (
    <>
      <HeroCarousel slides={SLIDES} />

      <div className="home-body">
        <section className="section" aria-labelledby="analyse-heading">
          <div className="section-head">
            <p className="eyebrow">Analyse</p>
            <h2 id="analyse-heading">Two ways to look at a world</h2>
            <p>
              Photographs show what a surface looks like. Reflectance spectra measure how it reflects light
              across many wavelengths. Spectra keeps the two separate, because they answer different questions.
            </p>
          </div>
          <div className="grid-2">
            <Feature to={ROUTES.photograph} image={moonUrl} size="major" title="Planetary Photograph"
                     body="Upload a colour image of Mars, the Moon or another body. Check its format, size, exposure and colour balance, with plain-language explanations."
                     cta="Inspect a photograph" />
            <Feature to={ROUTES.spectrum} image={marsUrl} size="major" title="Reflectance Spectrum"
                     body="Upload a reflectance spectrum as CSV. Spectra validates it, plots it and ranks its similarity to USGS laboratory reference spectra."
                     cta="Analyse a spectrum" />
          </div>
        </section>

        <section className="section" aria-labelledby="more-heading">
          <h2 id="more-heading" className="visually-hidden">Reference library and learning</h2>
          <div className="grid-2">
            <Feature to={ROUTES.explore} image={spectrumUrl} size="minor" title="Explore Library"
                     body="Eight laboratory reference spectra, their samples, instrument and caveats."
                     cta="Explore the library" />
            <Feature to={ROUTES.learn} image={iceUrl} size="minor" title="Learn"
                     body="How spectra are measured and compared, and the limits of what a match means."
                     cta="Learn the methods" />
          </div>
        </section>

        <section className="section" aria-labelledby="how-heading">
          <div className="section-head">
            <p className="eyebrow">How spectral comparison works</p>
            <h2 id="how-heading">From an uploaded file to ranked candidates</h2>
          </div>
          <ol className="steps">
            <li>
              <h3>Check the data</h3>
              <p>The file is validated. Missing rows and unsorted wavelengths are reported, and duplicates or infinite values stop the analysis rather than being silently changed.</p>
            </li>
            <li>
              <h3>Confirm the units</h3>
              <p>Wavelength (nm or µm) and reflectance (fraction or percent) are detected only when unambiguous. Otherwise you choose.</p>
            </li>
            <li>
              <h3>Align the wavelengths</h3>
              <p>If your wavelengths differ from the reference grid, Spectra explains the proposed interpolation and waits for your approval.</p>
            </li>
            <li>
              <h3>Rank similarity</h3>
              <p>SAM or RMSE scores rank the references. A lower score is a closer numerical match, not a probability or an identification.</p>
            </li>
          </ol>
        </section>

        <section className="section" aria-labelledby="scope-heading">
          <h2 id="scope-heading" className="visually-hidden">What Spectra does and does not do</h2>
          <div className="contrast">
            <div>
              <p className="eyebrow">What Spectra does</p>
              <ul className="bullets">
                <li>Validates uploaded spectra and explains every problem it finds.</li>
                <li>Plots spectra and reports basic measurements.</li>
                <li>Ranks numerical similarity to eight documented laboratory references.</li>
                <li>Describes photographs with measurements of brightness, colour and exposure.</li>
              </ul>
            </div>
            <div>
              <p className="eyebrow" style={{ color: "var(--accent-2)" }}>What it does not do</p>
              <ul className="bullets">
                <li>Identify minerals definitively. Matches are candidates, not identifications.</li>
                <li>Determine composition from an RGB photograph.</li>
                <li>Treat laboratory spectra as equivalent to planetary observations.</li>
                <li>Report probabilities or confidence percentages.</li>
              </ul>
            </div>
          </div>
        </section>
      </div>
    </>
  );
}
