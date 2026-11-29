export function startWorker(distribution?: string): Promise<{ origin: string; close(): Promise<void> }>;
