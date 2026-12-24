import { Ask } from "@/components/ask";

export default function Home() {
  return (
    <>
      <div className="flex flex-col gap-3">
        <h1 className="font-serif text-4xl text-balance">Ask Sri Lanka&apos;s labour law</h1>
        <p className="text-muted-foreground">
          Every answer cites the page of the Act it comes from. If the documents don&apos;t cover
          your question, you get the closest sections instead of a guess.
        </p>
      </div>
      <Ask />
    </>
  );
}
