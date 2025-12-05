This plan details the full requirements for developing the Django-based middleware application, which serves as the translation layer between the web-based Retail Application (e.g., Odoo/REST API) and the raw TCP/XML interface of the local eSocket.POS service.

***

# Project Plan: Django E-F-T Middleware

The objective is to create a robust middleware layer that receives standard HTTP requests (JSON/REST) from the Retail Application and securely communicates these requests to the local eSocket.POS service using its proprietary raw TCP/XML protocol.

## Phase 0: Technical Stack and Architecture

### 1. Environment and Components

The middleware sits locally alongside the core EFT system, interfacing with both the Retail Application and the eSocket.POS service.

| Component | Role | Requirement / Endpoint |
| :--- | :--- | :--- |
| **Retail Application** | Initiates transactions via REST requests. | Communicates using standard HTTP/JSON (e.g., `localhost:8080` in architecture diagram). |
| **Middleware (Django App)** | Translator and Integrity Layer. | Implements REST endpoints (Phase 2) and manages raw TCP connection (Phase 1). |
| **eSocket.POS Service** | Core EFT handler/API. | Listens on a specific **TCP port** (e.g., `localhost:23001` or configurable `55001`). |
| **Pin Pad (PED)** | Secure card/PIN entry (e.g., Ingenico Lane Series). | Managed exclusively by eSocket.POS via Serial Communication (e.g., COM4). |

### 2. Software Requirements

*   **Django Framework:** Used for defining RESTful endpoints and handling application logic.
*   **Python `socket` Library:** **Mandatory Requirement.** Due to the nature of the eSocket.POS XML interface, the middleware must use low-level socket programming to establish and manage the persistent TCP connection. Standard HTTP client libraries (like `requests`) **cannot** be used directly for communication with eSocket.POS.
*   **XML Serialization/Deserialization Library:** Required for building valid XML request messages and parsing XML responses (`<Esp:Interface>`).

## Phase 1: Core Communication Layer (Raw TCP/XML Protocol)

This is the most critical and complex part of the integration, as it deals directly with the eSocket.POS protocol specifications.

### 1. TCP Connection Management

| Requirement | Details | Source Reference |
| :--- | :--- | :--- |
| **Connection Endpoint** | Establish a **persistent TCP socket connection** to the local eSocket.POS instance. Use **`127.0.0.1`** as the IP address. The port must match the port configured on eSocket.POS (e.g., `23001`). |,, |
| **Session Lifecycle** | The connection must handle initial startup (`INIT`), ongoing transactions, and planned shutdown (`CLOSE`). | |

### 2. XML Message Framing

Every communication over the TCP socket must adhere to strict framing protocols:

*   **Length Indicator Header:** Before sending the XML payload, the middleware **must calculate the exact byte length** of the XML content and prepend a **2-byte binary header** indicating this length.
*   **Message Wrapper:** The entire payload must be contained within the top-level XML element: `<Esp:Interface xmlns:Esp="http://www.mosaicsoftware.com/Postilion/eSocket.POS/" Version="1.0">`.

## Phase 2: Django REST Endpoints

The Django application must expose secure REST endpoints to the Retail Application to trigger the required EFT operations.

| Endpoint (Example) | Corresponding XML Action | Purpose |
| :--- | :--- | :--- |
| `POST /api/session/init/` | `<Esp:Admin Action="INIT"/>` | Initializes the terminal session. |
| `POST /api/transaction/purchase/` | `<Esp:Transaction Type="PURCHASE"/>` | Initiates a purchase. |
| `POST /api/transaction/deposit/` | `<Esp:Transaction Type="DEPOSIT"/>` | Handles deposits (e.g., Change into Wallet, requiring ETT 6501). |
| `POST /api/transaction/reversal/` | `<Esp:Transaction Reversal="TRUE"/>` | Reverses a previous transaction, typically after a timeout. |
| `POST /api/inquiry/balance/` | `<Esp:Inquiry Type="BALANCE"/>` | Requests the balance of a cardholder's account. |
| `POST /api/inquiry/status/` | `<Esp:Inquiry Type="TRAN_INQUIRY"/>` | Queries the status of a specific transaction. |
| `POST /api/session/close/` | `<Esp:Admin Action="CLOSE"/>` | Closes the terminal session. |

## Phase 3: Transactional Logic and Data Mapping

The middleware must correctly map data received from the Retail App into mandatory XML fields and handle core transaction types.

### 1. Mandatory Fields (in XML Request)

The following properties must be included and correctly formatted for all relevant transactions:

| XML Property | Format/Length | Description | Source Reference |
| :--- | :--- | :--- | :--- |
| **`TerminalId`** | `ans..8` | Must match the terminal ID configured in eSocket.POS. |, |
| **`TransactionId`** | `n6` (numeric 6 digits) | Must be a unique value between 100000 and 999999. | |
| **`Type`** | `ans..` | Defines the transaction function (e.g., `PURCHASE`, `DEPOSIT`, `REFUND`, `BALANCE`). |, |
| **`TransactionAmount`** | `n..12` | The amount, expressed in **minor denomination** (e.g., cents/kobo/the smallest unit). |, |
| **`CurrencyCode`** | `n3` | The numeric ISO 4217 currency code (e.g., 840 for USD, 924 for ZWG). |, |

### 2. Transaction Type Requirements

| Transaction Type | Required XML Attributes | Notes |
| :--- | :--- | :--- |
| **Initialization** | `<Esp:Admin Action="INIT" TerminalId="X"/>` | Must be sent before processing EFT requests. |
| **Purchase/Refund** | `Type="PURCHASE"` or `Type="REFUND"` | Core financial transactions. |
| **Deposit for Change** | `Type="DEPOSIT" ExtendedTransactionType="6501"` | Specifically utilized for Change into Wallet transactions. |
| **Reversal** | `Reversal="TRUE"` | Must include the exact original `TerminalId`, `TransactionId`, `Type`, `ExtendedTransactionType`, `CurrencyCode`, and `TransactionAmount`. |
| **Balance Inquiry** | `Type="BALANCE"` | Transaction `Amount` is typically not required, as it is an inquiry. |

## Phase 4: Integrity, Error Handling, and State Management

### 1. Transaction ID (STAN) Management

The middleware must maintain system integrity by ensuring correct numbering logic:

*   The **`TransactionId` (STAN) must be unique** for every transaction sent from the terminal within the eSocket.POS retention period.
*   The counter must **increment by 1 for every transaction**.
*   The counter must be **persistent** (not reset on middleware restart).
*   The counter must **reset back to 100000** after reaching `999999`.
*   The middleware should include functionality to manage the Retrieval Reference Number (`RRN`) similarly, ensuring it is unique and incremented by 1 per transaction.

### 2. Timeout and Reversal Logic (Critical Integrity Check)

The POS Application (and thus the middleware) is responsible for monitoring timeouts and initiating reversals if necessary.

| System/Action | Expected Timeout | Responsibility |
| :--- | :--- | :--- |
| **Retail Application (Middleware)** | **Largest Timer: 90 seconds**. | If no response is received from eSocket.POS within this time, the middleware must assume a communication failure and initiate a reversal. |
| **eSocket.POS Service** | Secondary Timer: 60 seconds. | If eSocket.POS times out waiting for Postilion, it returns `ResponseCode="91"` (Issuer or Switch Inoperative) to the middleware. **The middleware MUST NOT reverse this itself, as eSocket.POS will handle it.** |
| **Reversal Condition** | Must only send a reversal request when the Retail Application **times out while waiting for a response**. |

### 3. Response Processing and Display Mapping

The middleware must parse the XML response, check the `ResponseCode` (field 39), and translate outcomes for the Retail Application.

*   If `ResponseCode="00"`, the transaction was **Approved**.
*   If `ResponseCode` is non-zero, the transaction was **Declined**.
*   The middleware must map ISO 8583 response codes received from eSocket.POS (e.g., "55" for Incorrect PIN, "61" for Exceeds withdrawal limit, "51" for Insufficient Funds) to the appropriate error messages for the Retail Application user.

## Phase 5: Operational Best Practices

### 1. Installation Dependency

The system is dependent on the **`eSocket.POS service` starting successfully before the Retail Application (middleware)** can operate, ensuring the PIN pad is correctly initialized.

### 2. Configuration Parameters

The middleware should retrieve necessary configuration variables (like `TerminalId` and target `ListenPort`) from its own local Django settings or environment variables, matching the configuration applied via the eSocket.POS Configuration Agent (`ConfigAgent`).

### 3. Testing Reference

During development and certification, the internal operations and transaction flows **must be validated against the behavior exhibited by the `iPOS Simulator`**. The sequence shown in the history (Connect, Send Init, Send Transaction/Inquiry) must be replicated by the middleware to ensure correct protocol adherence.