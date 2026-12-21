// The only module with Vite-only inputs (spec 4.2): Node unit tests never load it.
import workerPath from './engine.worker.js?worker&url'; // base-prefixed path of the built worker

const base = new URL(import.meta.env.BASE_URL, location.href);
export const workerUrl = new URL(workerPath, location.href).href;
export const engine = { // __FMEA_ENGINE__ = engine-paths.json (spec 4.6)
  indexURL: new URL(__FMEA_ENGINE__.py, base).href, // engine/py-314.0.8-<12 hex>/
  coreURL: new URL(__FMEA_ENGINE__.core, base).href, // engine/fmea-core-<12 hex>.json
  assetsURL: new URL(__FMEA_ENGINE__.assets, base).href, // engine/fmea-assets-<12 hex>.json
  packages: __FMEA_ENGINE__.packages,
};
export const markerKey = { // sign-in marker key and channel name (spec 4.4)
  '/FMEA-Genco/': 'fmea-genco.signin',
  '/FMEA-Genco/try/': 'fmea-genco-try.signin',
}[import.meta.env.BASE_URL]; // the Pages build allows only these two bases (spec 4.6)
