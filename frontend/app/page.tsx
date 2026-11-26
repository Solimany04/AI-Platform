import ApiStatus from "./api-status";

export default function Home() {
  return (
    <main className="page">
      <h1>AI Platform</h1>
      <p>Automation on your phone, powered by your own computer.</p>
      <ApiStatus />
    </main>
  );
}
