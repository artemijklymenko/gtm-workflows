# The map

Where each build sits in the life of a customer, from the plan to the renewal. Every build is on it once. What each one does and found is in the [build catalogue](CATALOGUE.md).

```mermaid
flowchart LR
    subgraph PLAN["Plan the year"]
        direction TB
        p1["Annual sales plan"]
        p2["Segment coverage"]
        p3["Commission calculator"]
    end
    subgraph FIND["Find and qualify"]
        direction TB
        f1["Inbound lead qualification"]
        f2["Outbound org maps"]
        f3["Buying signal routing"]
        f6["Target-account signal play (n8n)"]
        f4["Webinar follow-up"]
        f5["AI account scoring"]
    end
    subgraph SELL["Run the pipeline"]
        direction TB
        s1["Meeting notes to CRM updates"]
        s2["Deal assistant tool layer"]
        s3["Forecast and pipeline"]
        s4["Funnel reporting pack"]
    end
    subgraph CLOSE["Quote and contract"]
        direction TB
        c1["Quote approval routing"]
        c2["Contract redline review"]
    end
    subgraph CASH["Bill and collect"]
        direction TB
        b1["Deal to invoice"]
        b2["Order to fulfilment"]
        b3["Weekly cash forecast"]
    end
    subgraph KEEP["Keep and grow"]
        direction TB
        k1["Customer health and solution priority"]
        k2["Knowledge assistant"]
        k3["Partner compliance audit"]
    end
    subgraph BASE["Underneath all of it"]
        direction LR
        g1["CRM data quality monitor"]
        g2["GTM stack audit"]
        g3["Agent controls kit"]
        g4["AI agent registry and gate"]
    end
    PLAN --> FIND --> SELL --> CLOSE --> CASH --> KEEP
    BASE -.-> SELL
```
