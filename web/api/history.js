import { criarHandler } from "../lib/vercel.js";
import { fonteDoAmbiente } from "../lib/fonte.js";

export default criarHandler(() => fonteDoAmbiente());
