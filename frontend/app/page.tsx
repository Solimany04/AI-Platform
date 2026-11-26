import ApiStatus from "./api-status";

export default function Home() {
  return (
    <main className="mx-auto max-w-2xl px-4 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">AI Platform</h1>
      <p className="mt-2 text-neutral-600 dark:text-neutral-400">
        Automation on your phone, powered by your own computer.
      </p>
      <ApiStatus />
    </main>
  );
}
