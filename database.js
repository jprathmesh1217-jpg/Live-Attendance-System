const express = require("express");
const cors = require("cors");
require("dotenv").config();

const pool = require("./database");

const app = express();

app.use(cors());
app.use(express.json());

app.use(express.static("public"));

app.get("/", (req, res) => {
    res.send("Attendance System Backend Running");
});

app.get("/api/students", async (req, res) => {

    try {

        const result = await pool.query(
            "SELECT * FROM students ORDER BY roll_no"
        );

        res.json(result.rows);

    } catch (error) {

        console.error(error);

        res.status(500).json({
            message: "Error fetching students"
        });
    }
});

const PORT = process.env.PORT || 5000;

app.listen(PORT, () => {
    console.log(`Server running on http://localhost:${PORT}`);
});