# Security

## Reporting a problem

Please do not open a public issue. Use **Report a vulnerability** under the repository's **Security** tab, which
only the maintainer can read. Say what you did, what happened and what you expected.

## What is worth attacking

- **The public website** is plain files. It has no server, database, accounts or keys, so there is nothing to log in to
  and no SQL to inject. What counts here is code that runs in a visitor's browser.
- **The lab** runs on your own computer and holds your keys. It has no accounts and answers only on that computer.
  What counts here is another website or program that makes it do something, and keys that end up in a log, a file or
  the database. Do not open its port to a network: [docs/deploy.md](docs/deploy.md#why-the-lab-is-not-public).

Problems of the models themselves, such as giving in to pressure, are what this project measures. They are not
security problems of the code.
