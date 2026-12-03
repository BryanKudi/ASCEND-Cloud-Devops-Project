import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type CreateTaskBody, type Recipe, type RecipeDefinition, type RecipeStep } from "./api";
import { DEMO_MODE } from "./config";

const BUILTIN_RECIPES: Recipe[] = [
  {
    id: "event-publishing-pack",
    name: "Event Publishing Pack",
    description: "Create useful image and video versions for sharing an event.",
    steps: [
      { type: "image_resize", params: { width: 1080, height: 1080 } },
      { type: "format_converter", params: { output_format: "webp" } },
      { type: "video_quality", params: { resolution: "1080p" } },
    ],
    is_builtin: true,
  },
];

const STEP_LABELS: Record<RecipeStep["type"], string> = {
  image_resize: "Resize image",
  trim: "Trim video",
  video_quality: "Set video resolution",
  format_converter: "Convert format",
};
const IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"];
const VIDEO_EXTENSIONS = ["mp4", "mov", "avi", "webm"];
const OUTPUT_FORMATS = [...IMAGE_EXTENSIONS.filter((ext) => ext !== "jpeg"), ...VIDEO_EXTENSIONS];
const LOCAL_RECIPES_KEY = "ascend.demo.recipes";

type StepKind = RecipeStep["type"];
type BatchItem = { file: string; step: string; status: "queued" | "simulated" | "failed"; detail?: string };
type BatchResult = { recipeName: string; items: BatchItem[]; failures: number; simulated: boolean };

function defaultStep(type: StepKind, options: Record<string, string>): RecipeStep {
  switch (type) {
    case "image_resize":
      return { type, params: { width: Number(options.width), height: Number(options.height) } };
    case "trim":
      return { type, params: { start_seconds: Number(options.start_seconds), end_seconds: Number(options.end_seconds) } };
    case "video_quality":
      return { type, params: { resolution: options.resolution as "720p" | "1080p" | "4k" } };
    case "format_converter": {
      const outputFormat = options.output_format as "mp4" | "mov" | "avi" | "webm" | "jpg" | "png" | "webp";
      return { type, params: { output_format: outputFormat } };
    }
  }
}

function fileExtension(name: string) {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  return ext === "jpeg" ? "jpg" : ext;
}

function compatible(step: RecipeStep, file: File) {
  const ext = fileExtension(file.name);
  const image = IMAGE_EXTENSIONS.includes(ext);
  const video = VIDEO_EXTENSIONS.includes(ext);
  if (!image && !video) return false;
  if (step.type === "image_resize") return image;
  if (step.type === "trim" || step.type === "video_quality") return video;
  const output = step.params.output_format;
  return image ? IMAGE_EXTENSIONS.includes(output) && ext !== output : VIDEO_EXTENSIONS.includes(output) && ext !== output;
}

function taskForStep(step: RecipeStep, fileKey: string, file: File): CreateTaskBody {
  const ext = fileExtension(file.name);
  switch (step.type) {
    case "image_resize":
    case "trim":
    case "video_quality":
      return { type: step.type, file_url: fileKey, ...step.params } as CreateTaskBody;
    case "format_converter":
      return {
        type: step.type,
        file_url: fileKey,
        input_format: ext as "mp4" | "mov" | "avi" | "webm" | "jpg" | "png" | "webp",
        output_format: step.params.output_format,
      };
  }
}

function readLocalRecipes(): Recipe[] {
  try {
    const saved = localStorage.getItem(LOCAL_RECIPES_KEY);
    if (saved) return [...BUILTIN_RECIPES, ...(JSON.parse(saved) as Recipe[])];
  } catch {
    localStorage.removeItem(LOCAL_RECIPES_KEY);
  }
  return BUILTIN_RECIPES;
}

function stepDescription(step: RecipeStep) {
  switch (step.type) {
    case "image_resize": return `${step.params.width} × ${step.params.height} px`;
    case "trim": return `${step.params.start_seconds}s to ${step.params.end_seconds}s`;
    case "video_quality": return step.params.resolution;
    case "format_converter": return `Output .${step.params.output_format}`;
  }
}

export default function Recipes({ onLogout, onBatchSubmitted }: { onLogout: () => void; onBatchSubmitted: (id: string) => Promise<void> }) {
  const [recipes, setRecipes] = useState<Recipe[]>(() => DEMO_MODE ? readLocalRecipes() : []);
  const [loading, setLoading] = useState(!DEMO_MODE);
  const [error, setError] = useState("");
  const [page, setPage] = useState<"catalog" | "editor" | "run">("catalog");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [steps, setSteps] = useState<RecipeStep[]>([]);
  const [stepType, setStepType] = useState<StepKind>("image_resize");
  const [options, setOptions] = useState({ width: "1080", height: "1080", start_seconds: "0", end_seconds: "10", resolution: "1080p", output_format: "webp" });
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [runProgress, setRunProgress] = useState("");
  const [selectedRecipe, setSelectedRecipe] = useState<Recipe | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [batch, setBatch] = useState<BatchResult | null>(null);
  const [simulationProgress, setSimulationProgress] = useState(0);

  const refreshRecipes = useCallback(async () => {
    if (DEMO_MODE) {
      setRecipes(readLocalRecipes());
      return;
    }
    try {
      const response = await api.listRecipes();
      setRecipes(response.recipes);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof ApiError ? err.message : "Couldn't load recipes");
    } finally {
      setLoading(false);
    }
  }, [onLogout]);

  useEffect(() => {
    if (DEMO_MODE) return;
    let cancelled = false;
    api.listRecipes()
      .then((response) => {
        if (!cancelled) setRecipes(response.recipes);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 401) return onLogout();
        setError(err instanceof ApiError ? err.message : "Couldn't load recipes");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => { cancelled = true; };
  }, [onLogout]);

  useEffect(() => {
    if (!DEMO_MODE || !batch?.simulated || simulationProgress >= batch.items.length) return;
    const timer = window.setTimeout(() => setSimulationProgress((value) => value + 1), 850);
    return () => window.clearTimeout(timer);
  }, [batch, simulationProgress]);

  function beginNewRecipe() {
    setEditingId(null);
    setName("");
    setDescription("");
    setSteps([]);
    setError("");
    setPage("editor");
  }

  function editRecipe(recipe: Recipe, duplicate = false) {
    setEditingId(duplicate || recipe.is_builtin ? null : recipe.id);
    setName(duplicate || recipe.is_builtin ? `${recipe.name} copy` : recipe.name);
    setDescription(recipe.description);
    setSteps(recipe.steps);
    setError("");
    setPage("editor");
  }

  function addStep() {
    try {
      const step = defaultStep(stepType, options);
      setSteps((current) => [...current, step]);
      setError("");
    } catch {
      setError("Enter valid settings for this step.");
    }
  }

  function validStep(step: RecipeStep) {
    if (step.type === "image_resize") return step.params.width > 0 && step.params.height > 0;
    if (step.type === "trim") return step.params.start_seconds >= 0 && step.params.end_seconds > step.params.start_seconds;
    return true;
  }

  async function saveRecipe(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim().length < 2) return setError("Recipe name must be at least 2 characters.");
    if (steps.length === 0) return setError("Add at least one processing step.");
    if (steps.some((step) => !validStep(step))) return setError("Check the settings in each recipe step.");
    const body: RecipeDefinition = { name: name.trim(), description: description.trim(), steps };
    setSaving(true);
    setError("");
    try {
      if (DEMO_MODE) {
        const current = readLocalRecipes().filter((recipe) => !recipe.is_builtin);
        const existing = current.find((recipe) => recipe.id === editingId);
        const recipe: Recipe = { ...body, id: existing?.id ?? `local-${crypto.randomUUID()}`, is_builtin: false };
        const updated = existing ? current.map((item) => item.id === recipe.id ? recipe : item) : [...current, recipe];
        localStorage.setItem(LOCAL_RECIPES_KEY, JSON.stringify(updated));
      } else if (editingId) {
        await api.updateRecipe(editingId, body);
      } else {
        await api.createRecipe(body);
      }
      await refreshRecipes();
      setPage("catalog");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof ApiError ? err.message : "Couldn't save this recipe");
    } finally {
      setSaving(false);
    }
  }

  async function deleteRecipe(recipe: Recipe) {
    if (recipe.is_builtin) return;
    try {
      if (DEMO_MODE) {
        const custom = readLocalRecipes().filter((item) => !item.is_builtin && item.id !== recipe.id);
        localStorage.setItem(LOCAL_RECIPES_KEY, JSON.stringify(custom));
      } else {
        await api.deleteRecipe(recipe.id);
      }
      await refreshRecipes();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof ApiError ? err.message : "Couldn't delete this recipe");
    }
  }

  function startRun(recipe: Recipe) {
    setSelectedRecipe(recipe);
    setFiles([]);
    setBatch(null);
    setSimulationProgress(0);
    setError("");
    setPage("run");
  }

  async function submitRun(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedRecipe || !files.length || files.length > 20) return;
    const plan = files.flatMap((file) => selectedRecipe.steps
      .filter((step) => compatible(step, file))
      .map((step) => ({ file, step })));
    if (!plan.length) {
      setError("None of the selected files match this recipe's steps. Check the file types and recipe operations.");
      return;
    }
    setRunning(true);
    setError("");
    setBatch(null);
    try {
      if (DEMO_MODE) {
        const items: BatchItem[] = plan.map(({ file, step }) => ({
          file: file.name,
          step: STEP_LABELS[step.type],
          status: "simulated",
          detail: exampleOutputName(file, step),
        }));
        setBatch({ recipeName: selectedRecipe.name, items, failures: 0, simulated: true });
        setSimulationProgress(0);
        setPage("run");
        return;
      }

      const uploaded = new Map<File, string>();
      const tasks: CreateTaskBody[] = [];
      // Upload each source once, then submit the complete run in one request.
      // No jobs are queued if an upload fails partway through preparation.
      for (const { file, step } of plan) {
        let fileKey = uploaded.get(file);
        if (!fileKey) {
          setRunProgress(`Uploading file ${uploaded.size + 1} of ${new Set(plan.map((item) => item.file)).size}`);
          ({ file_key: fileKey } = await api.upload(file));
          uploaded.set(file, fileKey);
        }
        tasks.push(taskForStep(step, fileKey, file));
      }
      setRunProgress("Submitting batch…");
      const result = await api.createBatch(selectedRecipe.name, tasks);
      await onBatchSubmitted(result.batch_id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) return onLogout();
      setError(err instanceof ApiError ? err.message : "Couldn't run this recipe");
    } finally {
      setRunning(false);
      setRunProgress("");
    }
  }

  function exampleOutputName(file: File, step: RecipeStep) {
    const base = file.name.replace(/\.[^.]+$/, "");
    if (step.type === "format_converter") return `${base}.${step.params.output_format}`;
    if (step.type === "video_quality") return `${base}-${step.params.resolution}.mp4`;
    return `${base}-${step.type}.${fileExtension(file.name) || "mp4"}`;
  }

  function renderStep(step: RecipeStep, index: number, removable = false) {
    return (
      <div className="recipe-step-card" key={`${step.type}-${index}`}>
        <div><strong>{index + 1}. {STEP_LABELS[step.type]}</strong><span className="muted">{stepDescription(step)}</span></div>
        {removable && <button type="button" className="link danger" onClick={() => setSteps((current) => current.filter((_, i) => i !== index))}>Remove</button>}
      </div>
    );
  }

  const compatibleCount = selectedRecipe && files.length
    ? files.reduce((count, file) => count + selectedRecipe.steps.filter((step) => compatible(step, file)).length, 0)
    : 0;

  return (
    <>
      <div className="recipe-page-heading">
        <div>
          <span className="eyebrow">Workspace / Recipes</span>
          <h1 className="page-title">Workflow recipes</h1>
          <p className="muted">Save a set of media jobs and run it on a batch of files.</p>
        </div>
        {page === "catalog" && <button className="primary" onClick={beginNewRecipe}>Create recipe</button>}
      </div>

      {DEMO_MODE && <p className="demo-banner">Local demo mode · recipes are saved in this browser and processing is simulated.</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {loading && <p className="muted">Loading recipes…</p>}

      {page === "catalog" && !loading && (
        <div className="recipe-catalog">
          {recipes.map((recipe) => (
            <article className="card recipe-card" key={recipe.id}>
              <div className="recipe-intro">
                <div className="recipe-card-title"><h2 className="recipe-title">{recipe.name}</h2>{recipe.is_builtin && <span className="recipe-kicker">STARTER</span>}</div>
                <p className="muted">{recipe.description || "No description"}</p>
              </div>
              <div className="recipe-step-list">{recipe.steps.map((step, index) => renderStep(step, index))}</div>
              <div className="recipe-card-actions">
                <button className="primary" onClick={() => startRun(recipe)}>Run recipe</button>
                <button className="link" onClick={() => editRecipe(recipe, recipe.is_builtin)}>Customize</button>
                {!recipe.is_builtin && <button className="link danger" onClick={() => void deleteRecipe(recipe)}>Delete</button>}
              </div>
            </article>
          ))}
          {recipes.length === 0 && <p className="muted">No recipes yet. Create one from your processing steps.</p>}
        </div>
      )}

      {page === "editor" && (
        <form className="card recipe-form" onSubmit={saveRecipe}>
          <div className="recipe-intro">
            <span className="recipe-kicker">{editingId ? "EDIT RECIPE" : "NEW RECIPE"}</span>
            <h2 className="recipe-title">Build your workflow</h2>
            <p className="muted">Each step creates a separate result from the original file. Steps that do not match a file type are skipped.</p>
          </div>
          <label className="field"><span className="field-label">Recipe name</span><input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} placeholder="e.g. Website photo pack" required /></label>
          <label className="field"><span className="field-label">Description</span><input value={description} maxLength={300} onChange={(event) => setDescription(event.target.value)} placeholder="What does this workflow prepare?" /></label>

          <div className="field">
            <span className="field-label">Processing steps ({steps.length}/8)</span>
            {steps.length > 0 ? <div className="recipe-step-list">{steps.map((step, index) => renderStep(step, index, true))}</div> : <p className="muted">Add one or more supported media operations.</p>}
          </div>

          <div className="recipe-step-builder">
            <label className="field"><span className="field-label">Operation</span><select value={stepType} onChange={(event) => setStepType(event.target.value as StepKind)}>
              {Object.entries(STEP_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></label>
            {stepType === "image_resize" && <div className="row"><label className="inline">Width <input className="num" type="number" min={1} value={options.width} onChange={(event) => setOptions({ ...options, width: event.target.value })} /></label><label className="inline">Height <input className="num" type="number" min={1} value={options.height} onChange={(event) => setOptions({ ...options, height: event.target.value })} /></label><span className="muted">px</span></div>}
            {stepType === "trim" && <div className="row"><label className="inline">Start <input className="num" type="number" min={0} step="any" value={options.start_seconds} onChange={(event) => setOptions({ ...options, start_seconds: event.target.value })} /></label><label className="inline">End <input className="num" type="number" min={0} step="any" value={options.end_seconds} onChange={(event) => setOptions({ ...options, end_seconds: event.target.value })} /></label><span className="muted">seconds</span></div>}
            {stepType === "video_quality" && <label className="inline">Resolution <select value={options.resolution} onChange={(event) => setOptions({ ...options, resolution: event.target.value })}><option>720p</option><option>1080p</option><option>4k</option></select></label>}
            {stepType === "format_converter" && <label className="inline">Output format <select value={options.output_format} onChange={(event) => setOptions({ ...options, output_format: event.target.value })}>{OUTPUT_FORMATS.map((format) => <option key={format} value={format}>.{format}</option>)}</select></label>}
            <button type="button" className="secondary" onClick={addStep} disabled={steps.length >= 8}>Add step</button>
          </div>
          <div className="form-foot"><button type="button" className="link" onClick={() => setPage("catalog")}>Cancel</button><button className="primary" type="submit" disabled={saving || steps.length === 0}>{saving ? "Saving…" : "Save recipe"}</button></div>
        </form>
      )}

      {page === "run" && selectedRecipe && (
        <form className="card recipe-form" onSubmit={submitRun}>
          <div className="recipe-intro"><button type="button" className="link recipe-back" onClick={() => { setPage("catalog"); setBatch(null); }}>← Recipes</button><span className="recipe-kicker">RUN RECIPE</span><h2 className="recipe-title">{selectedRecipe.name}</h2><p className="muted">Choose files. Every compatible step will become a separate queued job.</p></div>
          <label className="field"><span className="field-label">Media files</span><input className="recipe-file-input" type="file" accept="image/*,video/*" multiple onChange={(event) => { setFiles(Array.from(event.target.files ?? [])); setBatch(null); }} /><span className="muted">Up to 20 files. Supported: JPG, PNG, WebP, MP4, MOV, AVI, WebM.</span></label>
          {files.length > 0 && <div className="recipe-file-list">{files.map((file) => <span className="recipe-file-chip" key={`${file.name}-${file.lastModified}`}>{file.name}</span>)}</div>}
          {files.length > 20 && <p className="error">Choose at most 20 files.</p>}
          <div className="recipe-plan"><span className="field-label">This recipe will run</span><div className="recipe-step-list">{selectedRecipe.steps.map((step, index) => renderStep(step, index))}</div><p className="muted">Each step reads the original upload and creates its own output. Incompatible file and step combinations are skipped.</p></div>
          {!batch && <div className="form-foot"><span className="muted">{files.length} file{files.length === 1 ? "" : "s"} · {compatibleCount} job{compatibleCount === 1 ? "" : "s"} planned</span><button className="primary" type="submit" disabled={!files.length || files.length > 20 || !compatibleCount || running}>{running ? (runProgress || "Submitting…") : DEMO_MODE ? "Simulate recipe" : "Run recipe"}</button></div>}
          {batch && (
            <div className="recipe-run">
              <div className="recipe-card-title"><h3 className="recipe-title">{batch.simulated ? "Simulated run" : "Recipe run submitted"}</h3><span className="badge demo">{batch.simulated ? (simulationProgress >= batch.items.length ? "Complete" : "Running") : `${batch.items.length - batch.failures} queued`}</span></div>
              {batch.simulated && <p className="recipe-notice">{simulationProgress >= batch.items.length ? "Demo complete. No files were uploaded and no cloud jobs were run." : `${simulationProgress} of ${batch.items.length} sample jobs complete. The browser is simulating the cloud workflow.`}</p>}
              {!batch.simulated && batch.failures > 0 && <p className="error">{batch.failures} operation{batch.failures === 1 ? "" : "s"} could not be submitted.</p>}
              <div className="recipe-batch-items">{batch.items.map((item, index) => <div className="recipe-batch-item" key={`${item.file}-${item.step}-${index}`}><span className={`recipe-step-dot${item.status === "queued" || (batch.simulated && index < simulationProgress) ? " complete" : batch.simulated && index === simulationProgress ? " active" : ""}`} /><span><strong>{item.file}</strong><small>{item.step}{item.detail ? ` · ${item.detail}` : ""}</small></span><span className="muted">{item.status === "failed" ? item.detail : batch.simulated ? (index < simulationProgress ? "Complete" : index === simulationProgress ? "Processing" : "Waiting") : "Queued"}</span></div>)}</div>
              {!batch.simulated && <p className="muted">Open the batch in the left panel to see progress and all results together.</p>}
              <button type="button" className="secondary" onClick={() => { setBatch(null); setFiles([]); }}>Run another batch</button>
            </div>
          )}
        </form>
      )}
    </>
  );
}
