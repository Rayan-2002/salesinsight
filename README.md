## Author

Rayan HEDIDAR

# SalesInsight — AI Business Data Assistant

An AI engineering portfolio project exploring how natural-language questions can be answered using structured sales data and the Model Context Protocol (MCP).

## The problem

 Business users often need answers about revenue, products, and regional performance without writing SQL. SalesInsight aims to turn their questions into calls to predefined analytics tools and explain the returned results.

Example questions:

    What was our monthly revenue between January and June 2026?
    Which five products generated the most revenue in September 2026?
    How did sales by region change between August and September 2026?


## Project architecture

In the planned design, **FastAPI** hosts the conversation and coordinates two separate connections. It calls the OpenAI API to interpret questions and explain results. It uses the **Model Context Protocol (MCP)** to discover and call three read-only tools on a local Python server. Only that server accesses SQLite.

```mermaid
flowchart TD
    U["Business user"] <--> UI["Streamlit frontend"]
    subgraph HOST["FastAPI backend · MCP host"]
        A["Chat and tool permissions"] <--> C["MCP client"]
    end
    subgraph SERVER["Local Python MCP server"]
        V["Argument validation"] <--> T["Read-only sales tools"]
    end
    UI <-->|HTTP| A
    A <-->|Model API| M["OpenAI model"]
    C <-->|MCP over stdio| V
    T <-->|Parameterized SQL| DB[("SQLite sales database")]
```

### How SalesInsight answers a question

> Which five products generated the most revenue in September 2026?

1. Streamlit sends the question to the FastAPI backend.
2. The host discovers the sales tools through its MCP client and sends their descriptions and argument schemas to the model.
3. The model proposes a call to `top_products`. With an exclusive end date, the proposed arguments would be:

   ```json
   {
     "start_date": "2026-09-01",
     "end_date": "2026-10-01",
     "limit": 5
   }
   ```

4. The host checks that the tool is allowed. The MCP client forwards the call to the server, which validates the date range and limit.
5. The server runs a predefined query against SQLite. SQL calculates revenue by product, sorts the totals, and returns up to five rows.
6. The host gives the rows to the model for a short explanation. Streamlit displays the explanation alongside the original rows and tool arguments so the user can verify the ranking.

**Why this matters** — The model chooses from a fixed set of operations. The tools accept structured arguments, never raw SQL. If the explanation misstates a figure, the user can check it against the database rows shown in Streamlit.

## Sales tools

| Example question | Planned tool | Result |
| --- | --- | --- |
| What was our monthly revenue from January through June 2026? | `sales_by_month(start_date, end_date)` | Revenue and order count per month |
| Which five products generated the most revenue in September 2026? | `top_products(start_date, end_date, limit)` | Products ranked by revenue |
| How did revenue change by region from August to September 2026? | `sales_by_region(start_date, end_date)` | Revenue by region for one period. Call once per month to compare. |

### Data and metric definitions

The planned SQLite schema has four tables. Each customer in `customers` can place multiple `orders`. Each row in `order_items` links one order to a product in `products`. The data generator will use a fixed seed so anyone can reproduce the demo.

The following conventions are proposed for the first SQL tests.

- **Dates** include the start date and exclude the end date. September ends at the start of October 1.
- **Revenue** sums quantity multiplied by the unit price recorded on each completed order line. Store prices in integer cents and use one currency throughout the demo.
- **Order count** counts distinct completed orders. An order containing three products counts once.
- **Region** uses the region recorded on the order. Cancelled orders contribute neither revenue nor order count.

## Implementation roadmap

- [x] Build the calculator sandbox and complete its security checks.
- [x] Define the SalesInsight architecture and initial tool contracts.
- [ ] Finalize the schema and metric definitions, then generate synthetic data.
- [ ] Write the three queries and verify them against hand-calculated examples with pytest.
- [ ] Expose the queries through the MCP Python SDK and test invalid arguments.
- [ ] Connect the FastAPI host, MCP client, and OpenAI model.
- [ ] Build the Streamlit chat view with tables and tool-call details.
- [ ] Evaluate the assistant, publish failure cases, and record a short demo.

The first release targets a local demonstration. Charts, deployment, user authentication, retrieval-augmented generation, and multiple agents are outside its scope.

## Evaluation

Test 20–30 questions against independently verified SQL results. Score tool selection, arguments, numerical accuracy, and whether the explanation matches the returned rows. Record response time and document failures.

| Test case | Expected behavior |
| --- | --- |
| A sale occurs on October 1 | Exclude it from September revenue |
| A period has no sales | Explain that no matching orders were found |
| The user asks for the “best” product without a metric | Ask which metric to use |
| The user asks for profit without cost data | Explain that profit cannot be calculated from the available data |

## Running locally

The sales application has no verified launch command yet. Setup instructions will cover dependency installation, database generation, configuration, and startup once the first end-to-end query works.

Use synthetic data for the demo. Keep API credentials in a local, ignored `.env` file and put only placeholders in `.env.example`. Exclude databases, logs, virtual environments, and private data from version control. Hosted model calls may incur charges.

## Author and references

**Rayan HEDIDAR**

SalesInsight is an independent project informed by [Microsoft MCP for Beginners](https://github.com/microsoft/mcp-for-beginners) and the [Model Context Protocol documentation](https://modelcontextprotocol.io/). Retain the applicable license notices and attribution for any adapted code.