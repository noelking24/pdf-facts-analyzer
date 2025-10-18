# PDF facts analyzer

A web application that extracts specific facts from PDF documents. Users can upload a PDF and provide a list of pointers (questions or facts to extract), and the app will return the relevant information.

## Features
- Upload pdf document
- Select or upload pointers json (to extract from pdf)
- Click `Submit`

## How this works
### Backend
- Run these commands[install required dependencies]:
    ```bash
    cd backend
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    ```
- Then run this command to start the server:
    ```bash
    uvicorn main:app --reload
    ```

### Frontend
- Run these commands to install dependencies and start application:
    ```bash
    cd frontend
    npm install
    npm run dev
    ```
- Open application in web : `http://localhost:5173`