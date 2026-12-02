import type { ReactNode } from "react";
import { Link } from "react-router";

import { PageHeader } from "../components/ui/PageHeader";
import { ContinuumDiagram, SamplingDiagram } from "../features/learn/Diagrams";
import { ROUTES } from "../routes";

/**
 * Learn → Methods and sources.
 *
 * The table of contents and the section headings come from the same list, so
 * their labels cannot drift apart. Statements about what Spectra does were
 * checked against src/spectral (matching.py, preprocessing.py) and
 * src/data/catalogue.py.
 */
const SECTIONS = [
  { id: "reflectance", title: "Reflectance spectra" },
  { id: "absorption", title: "Absorption bands and spectral signatures" },
  { id: "imaging", title: "RGB, multispectral and hyperspectral data" },
  { id: "lab-vs-spacecraft", title: "Laboratory versus spacecraft spectra" },
  { id: "continuum", title: "Continuum removal" },
  { id: "comparing", title: "Comparing spectra: SAM and RMSE" },
  { id: "identification", title: "Similarity, uncertainty and identification" },
  { id: "library", title: "The reference library" },
  { id: "how", title: "How Spectra works" },
  { id: "glossary", title: "Glossary" },
] as const;

type SectionId = (typeof SECTIONS)[number]["id"];

/** The eight catalogue entries (src/data/catalogue.py). */
const LIBRARY = [
  "Hematite (GDS27)", "Olivine (GDS71.b)", "Enstatite (NMNH128288)", "Labradorite (HS17.3B)",
  "Jarosite (JR2501)", "Kaolinite (KGa-1)", "Montmorillonite (SWy-1)", "Gypsum (HS333.3B)",
];

function Section({ id, children }: { id: SectionId; children: ReactNode }) {
  const title = SECTIONS.find((s) => s.id === id)!.title;
  return (
    <section id={id} aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`}>{title}</h2>
      {children}
    </section>
  );
}

export function LearnPage() {
  return (
    <>
      <PageHeader eyebrow="Learn" title="Methods and sources">
        The ideas behind Spectra, explained plainly, with the limits of each method stated alongside it.
      </PageHeader>

      <div className="learn-layout">
        <nav className="toc" aria-label="On this page">
          <ol>
            {SECTIONS.map((s) => <li key={s.id}><a href={`#${s.id}`}>{s.title}</a></li>)}
          </ol>
        </nav>

        <article className="learn-article">
          <Section id="reflectance">
            <p>
              A reflectance spectrum shows what fraction of incoming light a surface reflects at each wavelength,
              from 0 (none) to 1 (all), or the same as a percentage. It is measured in many narrow wavelength
              intervals called <em>channels</em>. Spectra uses nanometres (nm): 1000 nm is 1 micrometre (µm).
              Visible light spans roughly 400–700 nm; the near-infrared, where many minerals have their clearest
              features, continues to about 2500 nm and beyond.
            </p>
            <p>
              Laboratory spectra, like those in the USGS library, are measured under controlled lighting and viewing
              geometry on prepared samples. That makes them good references, but also different from what a spacecraft
              records (see <a href="#lab-vs-spacecraft">laboratory versus spacecraft spectra</a>).
            </p>
          </Section>

          <Section id="absorption">
            <p>
              A material absorbs light more strongly at some wavelengths than others, which shows as dips called
              absorption bands (or absorption features). The word “band” is also used for an instrument channel; on
              this page it means an absorption feature unless stated otherwise.
            </p>
            <h3>Why absorption bands occur</h3>
            <ul className="bullets">
              <li>
                <strong>Electronic processes.</strong> Ions of transition metals, mainly iron, absorb light as their
                electrons change energy level. Ferrous iron (Fe²⁺) in olivine and pyroxene causes broad bands near
                1000 nm, and pyroxenes have a second band near 2000 nm. Ferric iron (Fe³⁺) in oxides such as hematite
                absorbs strongly below about 550 nm, which makes them look red, and has a band near 850–900 nm.
              </li>
              <li>
                <strong>Vibrational processes.</strong> Bonds such as O–H, H–O–H (water) and metal–OH vibrate at
                characteristic frequencies. In the near-infrared we see their overtones and combinations, which are
                usually narrower than the iron bands.
              </li>
            </ul>
            <h3>Examples in the visible and near-infrared</h3>
            <div className="table-wrap">
              <table>
                <caption className="visually-hidden">Typical absorption features, their causes and examples</caption>
                <thead><tr><th>Near</th><th>Cause</th><th>Examples</th></tr></thead>
                <tbody>
                  <tr><td>below 550 nm, 850–900 nm</td><td>Ferric iron (Fe³⁺)</td><td>Hematite; jarosite</td></tr>
                  <tr><td>1000 nm (and 2000 nm)</td><td>Ferrous iron (Fe²⁺)</td><td>Olivine; pyroxenes such as enstatite (both bands)</td></tr>
                  <tr><td>1250 nm, weak</td><td>Small amounts of Fe²⁺</td><td>Plagioclase feldspar such as labradorite</td></tr>
                  <tr><td>1400 nm</td><td>O–H and water together</td><td>Clays, hydrated sulfates</td></tr>
                  <tr><td>1900 nm</td><td>Molecular water (H₂O)</td><td>Gypsum, montmorillonite; absent if only O–H is present</td></tr>
                  <tr><td>2200 nm</td><td>Al–OH</td><td>Kaolinite (a doublet near 2160 and 2210 nm), montmorillonite</td></tr>
                  <tr><td>2250–2350 nm</td><td>Fe–OH and Mg–OH</td><td>Jarosite (near 2265 nm); Fe/Mg clays</td></tr>
                </tbody>
              </table>
            </div>
            <p style={{ marginTop: 16 }}>
              A material's <em>spectral signature</em> is the combination of its band positions, shapes and depths
              together with the overall brightness and slope of its spectrum. Band positions shift with composition
              (for example, the olivine band moves as the iron-to-magnesium ratio changes), and band depth and
              brightness change with grain size, mixing and temperature, so one mineral does not have a single
              fixed spectrum.
            </p>
          </Section>

          <Section id="imaging">
            <SamplingDiagram />
            <div className="grid-2">
              <div>
                <h3>Colour (RGB) photographs</h3>
                <ul className="bullets">
                  <li>Three broad bands covering roughly 400–700 nm.</li>
                  <li>Excellent for shape, texture, craters, layering and brightness differences.</li>
                  <li>Colour depends on the camera, white balance, processing, lighting and atmosphere, so pixel values are not calibrated reflectance.</li>
                  <li>
                    <strong>An RGB photograph alone cannot establish mineral composition.</strong> Different materials can
                    produce the same colour, and most diagnostic absorptions are narrower than the bands or lie outside the
                    visible range.
                  </li>
                </ul>
              </div>
              <div>
                <h3>Multispectral and hyperspectral data</h3>
                <ul className="bullets">
                  <li>
                    <strong>Multispectral</strong> instruments record a few to a few tens of separate bands, often through
                    filters. They can map where spectra differ and hint at some broad absorptions, but gaps between bands
                    leave many features unmeasured.
                  </li>
                  <li>
                    <strong>Hyperspectral</strong> instruments (imaging spectrometers) record hundreds of narrow, contiguous
                    channels, giving a full spectrum for every pixel. CRISM on NASA's Mars Reconnaissance Orbiter, for
                    example, recorded 544 channels from about 360 to 3900 nm.
                  </li>
                  <li>Even a full spectrum gives evidence about minerals, not proof (see below).</li>
                </ul>
              </div>
            </div>
            <p className="muted">
              Spectra's <Link to={ROUTES.photograph}>photograph page</Link> reports pixel statistics such as
              brightness and colour balance. They describe the image file, not the surface's composition.
            </p>
          </Section>

          <Section id="lab-vs-spacecraft">
            <p>
              A laboratory spectrum and a spacecraft spectrum of the same mineral can look different for reasons that
              have nothing to do with what the mineral is:
            </p>
            <ul className="bullets">
              <li><strong>What is measured.</strong> Spacecraft record radiance, which is converted to a reflectance-like quantity (often I/F) and corrected for the angles of the Sun and the instrument. Each step leaves some error.</li>
              <li><strong>Atmosphere.</strong> On Mars, carbon dioxide absorbs strongly near 2000 nm, and dust and ice hazes alter the whole spectrum. Telescopes on Earth look through water-vapour bands near 1400 and 1900 nm. Imperfect corrections can hide real features or create false ones.</li>
              <li><strong>Mixing.</strong> One pixel covers metres to kilometres and usually contains several materials. Finely intermixed grains do not combine as a simple average.</li>
              <li><strong>Grain size and texture.</strong> They change band depth and overall brightness.</li>
              <li><strong>Coatings and weathering.</strong> Dust can coat Martian rocks. On airless bodies such as the Moon, space weathering darkens and reddens spectra and weakens their bands.</li>
              <li><strong>Temperature.</strong> It shifts and broadens bands slightly, and on warm surfaces thermal emission adds to the signal at longer wavelengths (on Mars, noticeably beyond about 3000 nm).</li>
              <li><strong>The instrument.</strong> Spectral resolution, calibration and noise differ between instruments. A laboratory sample is also one specimen, while a mineral's composition varies from place to place.</li>
            </ul>
          </Section>

          <Section id="continuum">
            <ContinuumDiagram />
            <p>
              The <em>continuum</em> is the overall background shape of a spectrum outside its absorption features.
              Spectra approximates it with the upper convex hull, like a string stretched over the top of the curve,
              and divides the spectrum by it. Absorption features then appear as dips below 1, so their positions and
              depths can be compared even when overall slopes differ.
            </p>
            <ul className="bullets">
              <li>Spectra applies it to both spectra over the same channels, after any wavelength range you choose. The result depends on that range, and the convex hull is a common choice of continuum, not the only one.</li>
              <li>
                Band depth is often defined as 1 − R(band) ÷ R(continuum) at the band minimum. Spectra does not
                currently calculate band depths or band centres; it compares whole spectra.
              </li>
            </ul>
          </Section>

          <Section id="comparing">
            <h3>Spectral Angle Mapper (SAM)</h3>
            <p>
              SAM treats each spectrum as a list of numbers (a vector) and measures the angle θ between your spectrum
              u and a reference r:
            </p>
            <p className="formula"><code>θ = arccos( Σ uᵢrᵢ ÷ (√Σ uᵢ² · √Σ rᵢ²) )</code></p>
            <ul className="bullets">
              <li>0 means the same shape; larger angles mean less similar. For non-negative reflectance the angle lies between 0 and π/2 radians (0–90°). Spectra reports it in both.</li>
              <li>Multiplying a spectrum by a constant (making it uniformly brighter or darker) does not change the angle.</li>
              <li>It is still affected by additive offsets and differences in slope, and every channel counts equally, so a broad featureless region can outweigh a narrow diagnostic band.</li>
            </ul>
            <h3>Root mean square error (RMSE)</h3>
            <p className="formula"><code>RMSE = √( mean of (uᵢ − rᵢ)² )</code></p>
            <p>
              RMSE is the typical channel-by-channel difference, in reflectance units after any preprocessing. 0 means
              identical values. It is sensitive to overall brightness, so Spectra lets you normalise (divide by the
              maximum or mean) or remove the continuum first.
            </p>
            <h3>Matching wavelengths</h3>
            <p>
              Two spectra can only be compared channel by channel at the same wavelengths. When an upload uses different
              wavelengths, Spectra can estimate its values at the reference wavelengths by linear interpolation, but
              only with your approval. Interpolation does not create new spectral resolution: it does not extrapolate,
              does not bridge gaps in your data and does not simulate another instrument's bandpass, and features
              narrower than your point spacing cannot be recovered.
            </p>
          </Section>

          <Section id="identification">
            <p>Spectra keeps three kinds of statement apart:</p>
            <div className="tiers">
              <div className="tier tier--observed">
                <h3>Measured observation</h3>
                <p>What the data show: a reflectance value at a wavelength, or a pixel's brightness.</p>
              </div>
              <div className="tier tier--candidate">
                <h3>Candidate match</h3>
                <p>A reference spectrum that is numerically similar. This is what Spectra reports.</p>
              </div>
              <div className="tier tier--confirmed">
                <h3>Confirmed identification</h3>
                <p>Needs diagnostic features, geological context and independent evidence. Spectra does not make these.</p>
              </div>
            </div>
            <h3>How uncertain is a ranking?</h3>
            <ul className="bullets">
              <li>A similarity score is not a probability or a confidence level, and Spectra does not estimate error bars for it.</li>
              <li>Noise, calibration and the steps above all affect scores. When two candidates score nearly the same, their order may not be meaningful; the results show the gap to the next candidate so you can judge this.</li>
              <li>Changing the method, wavelength range or preprocessing can change the order.</li>
              <li>Each reference is a single mineral. Spectra does not separate (unmix) a mixture, which may score closest to one of its components, or to none of them.</li>
              <li>A material missing from the library can never appear, so the best-ranked candidate can still be wrong.</li>
              <li>Reflectance spectra alone do not determine elemental composition.</li>
            </ul>
          </Section>

          <Section id="library">
            <p>
              Spectra's references come from the USGS Spectral Library Version 7, a public collection of spectra
              measured on carefully described samples (Kokaly et al., 2017, USGS Data Series 1035,{" "}
              <a href="https://doi.org/10.3133/ds1035">doi:10.3133/ds1035</a>; data release{" "}
              <a href="https://doi.org/10.5066/F7RR1WDJ">10.5066/F7RR1WDJ</a>). It is in the US public domain.
            </p>
            <p>The current library is small and experimental: eight spectra, chosen provisionally.</p>
            <ul className="bullets" aria-label="Reference spectra in the library">
              {LIBRARY.map((name) => <li key={name}>{name}</li>)}
            </ul>
            <ul className="bullets" style={{ marginTop: 16 }}>
              <li>All eight were measured with the USGS Beckman spectrometer (variants labelled a, b and c, whose meaning the archive does not define) and share one 480-channel grid from about 205 to 2976 nm.</li>
              <li>Features beyond about 3000 nm, and thermal-infrared spectra, are not covered.</li>
              <li>Many minerals reported on Mars are not included, for example iron- and magnesium-rich clays such as nontronite and saponite, carbonates, hydrated silica, and water or carbon-dioxide ice. The montmorillonite reference is an aluminium-rich clay and does not represent those iron and magnesium clays.</li>
              <li>Labels in the archive filenames are reproduced verbatim. Whether each sample is natural or synthetic is not stated, and Spectra does not claim it.</li>
            </ul>
            <p>
              See the <Link to={ROUTES.explore}>reference library</Link> for each sample's details and caveats.
            </p>
          </Section>

          <Section id="how">
            <ol className="bullets">
              <li><strong>Check.</strong> The uploaded CSV is validated. Problems are reported; duplicate wavelengths and infinite values are never silently changed.</li>
              <li><strong>Units.</strong> Wavelength and reflectance units are detected only when unambiguous; otherwise you choose. Conversions are listed and your uploaded values are kept.</li>
              <li><strong>Align.</strong> If your wavelengths differ from the reference grid, Spectra explains the proposed interpolation and its limits, and waits for your approval.</li>
              <li><strong>Compare.</strong> The chosen method scores each reference over the channels both spectra share. References that cannot be compared are listed with the reason.</li>
              <li><strong>Report.</strong> Candidates are ranked with their score, units, channels compared, warnings and the limitations of each reference.</li>
            </ol>
            <p>
              Try it on the <Link to={ROUTES.spectrum}>reflectance spectrum page</Link>.
            </p>
            <p className="muted">
              All scientific processing runs in Spectra's Python backend. The web interface only displays its results.
            </p>
          </Section>

          <Section id="glossary">
            <dl className="glossary">
              <dt>Absorption band</dt>
              <dd>A range of wavelengths where reflectance dips because the material absorbs light there.</dd>
              <dt>Channel</dt>
              <dd>One narrow wavelength interval that an instrument measures. Also called a band, especially for cameras.</dd>
              <dt>Continuum</dt>
              <dd>The background shape of a spectrum outside its absorption bands. Spectra uses the upper convex hull.</dd>
              <dt>I/F</dt>
              <dd>A common reflectance-like quantity for spacecraft data: the measured radiance divided by that of a perfectly diffuse surface lit head-on by the Sun at the same distance.</dd>
              <dt>Reflectance</dt>
              <dd>The fraction of incoming light a surface reflects at a given wavelength.</dd>
              <dt>Spectral resolution</dt>
              <dd>How narrow an instrument's channels are, often given as the bandpass (FWHM). Coarse resolution blurs narrow features.</dd>
              <dt>Spectral signature</dt>
              <dd>The combination of band positions, shapes and depths, brightness and slope that characterises a material.</dd>
              <dt>Candidate match</dt>
              <dd>A reference that is numerically similar to your spectrum. Not an identification.</dd>
            </dl>
          </Section>
        </article>
      </div>
    </>
  );
}
