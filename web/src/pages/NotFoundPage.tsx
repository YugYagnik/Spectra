import { Link } from "react-router";

import { EmptyState } from "../components/ui/Feedback";
import { ROUTES } from "../routes";

export function NotFoundPage() {
  return (
    <EmptyState title="Page not found">
      <p>There is no page at this address.</p>
      <Link className="btn btn-primary" to={ROUTES.home}>Go to the home page</Link>
    </EmptyState>
  );
}
