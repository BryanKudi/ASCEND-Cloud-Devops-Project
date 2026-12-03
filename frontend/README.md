# React + TypeScript + Vite

## Run the local workflow demo

Workflow recipes can be demonstrated without the backend, AWS, or Supabase.
From this directory:

```bash
npm install
VITE_DEMO_MODE=true npm run dev
```

Open the URL printed by Vite. The app opens directly to **Workflow recipes**.
Create or customize a recipe, select image or video files, and click **Simulate
recipe**. ASCEND simulates the queue steps and example outputs in the browser.
Recipes are stored in local browser storage; no file contents leave the browser.

For the cloud-backed workflow, start the FastAPI backend with its existing
AWS/Supabase configuration, apply `backend/db/migrations/2026-11-15_recipes.sql`
to Supabase, and run `npm run dev` without `VITE_DEMO_MODE=true`. Recipes are
saved per user. Running one uploads each selected file once, then submits each
compatible step through the existing `/tasks` API and SQS queue. Each step
creates a separate output from the original file; the current system does not
chain one step's output into the next step.
For a deployed frontend, set backend `CORS_ORIGINS` to the frontend site's
origin; the local default is `http://localhost:5173`.

---

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type-aware lint rules:

```js
export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...

      // Remove tseslint.configs.recommended and replace with this
      tseslint.configs.recommendedTypeChecked,
      // Alternatively, use this for stricter rules
      tseslint.configs.strictTypeChecked,
      // Optionally, add this for stylistic rules
      tseslint.configs.stylisticTypeChecked,

      // Other configs...
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

You can also install [eslint-plugin-react-x](https://github.com/Rel1cx/eslint-react/tree/main/packages/plugins/eslint-plugin-react-x) and [eslint-plugin-react-dom](https://github.com/Rel1cx/eslint-react/tree/main/packages/plugins/eslint-plugin-react-dom) for React-specific lint rules:

```js
// eslint.config.js
import reactX from 'eslint-plugin-react-x'
import reactDom from 'eslint-plugin-react-dom'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      // Other configs...
      // Enable lint rules for React
      reactX.configs['recommended-typescript'],
      // Enable lint rules for React DOM
      reactDom.configs.recommended,
    ],
    languageOptions: {
      parserOptions: {
        project: ['./tsconfig.node.json', './tsconfig.app.json'],
        tsconfigRootDir: import.meta.dirname,
      },
      // other options...
    },
  },
])
```

Recipe runs are saved as batches. Each run appears once in Recent jobs and
opens a results page with aggregate status, previews, and downloads for all
operations. Apply `backend/db/migrations/2026-11-20_job_batches.sql` before
using this version. The frontend uploads sources, then calls `POST /task-batches`
to save the full membership before queueing operations. Individual jobs and
worker messages retain their existing format. Existing ungrouped jobs remain
individual entries unless explicitly assigned to a batch.
