import { Page } from "../components/Page";

/** For a mistake in the code of a page. Failed requests are shown by RequestContent. */
export function CrashPage() {
  return (
    <Page title="Something went wrong">
      <p role="alert" className="text-red-700">
        This page stopped because of an error. The other pages can still be used.
      </p>
    </Page>
  );
}
