import { Workspace } from "@/components/workspace/workspace"

// The browser checks the login before it shows the page, so there is nothing to prerender.
export const instant = false

export default function Home() {
  return <Workspace />
}
