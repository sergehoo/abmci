import { z } from "zod";

// CSP stricte (aucun eval) : zod sans compilation à la volée, sinon il sonde Function("") et le
// navigateur journalise une violation de sécurité
z.config({ jitless: true });

export { z };
