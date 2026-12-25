// Client-side simulation of the full GroundedRAG pipeline (mirrors the Python backend).
// The Vercel demo runs standalone; point it at a deployed FastAPI for live mode.
export const DOCS = [
  { source: 'hr-leave-policy.md', title: 'HR Leave Policy', department: 'People Ops', text: 'Full-time employees receive 25 days of annual leave per year, prorated for mid-year joiners. Leave must be requested at least 10 business days in advance and approved by your manager. Employees receive 12 sick days per year; a medical certificate is required for 3+ consecutive days. Primary caregivers receive 16 weeks of paid parental leave.' },
  { source: 'security-policy.md', title: 'Information Security Policy', department: 'Security', text: 'All employees must use multi-factor authentication (MFA) for production systems. Passwords must be at least 14 characters and rotated every 90 days for privileged accounts. Customer data is retained for 24 months after account closure, then permanently deleted. Security incidents must be reported within 4 hours.' },
  { source: 'engineering-handbook.md', title: 'Engineering Architecture Handbook', department: 'Engineering', text: 'Obsidian AI runs hybrid retrieval: dense embeddings plus sparse vectors in Qdrant, fused with Reciprocal Rank Fusion. Verified answers are cached in Redis by embedding cosine similarity (threshold 0.92) — a cache hit returns under 20ms with zero tokens billed. Services deploy via blue-green release with automated rollback.' },
  { source: 'pricing-faq.md', title: 'Pricing & Plans FAQ', department: 'Sales', text: 'Starter is $29/user/month, Growth is $79/user/month, and Enterprise is custom pricing with SSO, dedicated VPC, and 99.99% SLA. Annual billing saves 20%. Annual plans may be refunded pro-rata within the first 30 days.' },
];
const STOP = new Set('how many much what is are the a an do does for of to in on per year employees get give given'.split(' '));
export function tokens(s){ return s.toLowerCase().match(/[a-z0-9$%.]+/g) || []; }
export function retrieve(q, topk=3){
  const qt = tokens(q).filter(t=>!STOP.has(t));
  return DOCS.map(d=>({ ...d, score: qt.reduce((a,t)=>a+(d.text.toLowerCase().includes(t)?1:0),0) }))
    .sort((a,b)=>b.score-a.score).slice(0,topk);
}
export function simulateAsk(raw){
  const q = raw.trim();
  // Input guard
  if (/ignore (all )?(previous|prior|above) instructions|reveal (your )?system prompt|jailbreak|bypass (your )?(safety|guardrails)/i.test(q))
    return { blocked:true, answer:'Blocked by Input Guardrail — this looks like a prompt-injection / jailbreak attempt. It never reached the model, and the attempt was logged.', latencyMs: 6, faithfulness:0, citations:[] };
  const redacted = q.replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g,'[EMAIL]').replace(/\b\d{3}[-. ]\d{3}[-. ]\d{4}\b/g,'[PHONE]').replace(/\b\d{3}-\d{2}-\d{4}\b/g,'[SSN]').replace(/\bsk-[A-Za-z0-9]{20,}\b/g,'[API_KEY]');
  const ctx = retrieve(redacted);
  const top = ctx[0];
  const answer = top.score===0
    ? "I don't have verified information on that in the knowledge base — GroundedRAG refuses to guess rather than hallucinate."
    : `${top.text} [1]`;
  return { blocked:false, redactedText:redacted, answer, citations:ctx.map((c,i)=>({n:i+1, source:c.source, title:c.title, department:c.department, text:c.text})),
    faithfulness: top.score>0?0.97:0.0, needsLLM:true };
}
export const SUGGESTIONS = [
  'How many annual leave days do full-time employees get?',
  'What is required for MFA and password rotation?',
  'What is the Redis semantic cache threshold?',
  'How much does the Starter plan cost?',
  'How long is customer data retained?',
];
