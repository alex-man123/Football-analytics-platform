import { Link } from "react-router";

import { Page } from "../components/Page";

export function NotFoundPage() {
  return (
    <Page title="Page not found">
      <p className="text-slate-600">There is no page at this address.</p>
      <Link to="/" className="mt-3 inline-block font-medium underline">Go to the Dashboard</Link>
    </Page>
  );
}
