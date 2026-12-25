import { Link } from 'react-router';

export const Missing = () => (
  <div className="grid justify-items-start gap-4 py-16">
    <h1 className="display text-4xl">There is no such page</h1>
    <Link to="/" className="control solid">
      Go home
    </Link>
  </div>
);
