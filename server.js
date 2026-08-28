const express = require("express");
const cors = require("cors");
const { Pool } = require("pg");
const nodemailer = require("nodemailer");
require("dotenv").config();

const app = express();

app.use(cors());
app.use(express.json());

// PostgreSQL Connection Pool
const pool = new Pool({
    user: process.env.DB_USER || "postgres",
    host: process.env.DB_HOST || "localhost",
    database: process.env.DB_NAME || "attendance_db",
    password: process.env.DB_PASSWORD || "Jpr@2005",
    port: parseInt(process.env.DB_PORT || "5432"),
});

// Configure Nodemailer with Gmail SMTP
const transporter = nodemailer.createTransport({
    host: "smtp.gmail.com",
    port: 465,
    secure: true, // true for 465, false for 587
    auth: {
        user: process.env.GMAIL_USER || "your-college-email@gmail.com",
        pass: process.env.GMAIL_APP_PASSWORD || "your-gmail-app-password",
    },
});

app.get("/", (req, res) => {
    res.json({ message: "Live Attendance System API Running" });
});

/**
 * POST /api/attendance/notify-defaulters
 * Calculates monthly attendance per student per subject, filters defaulters (< 75%),
 * dispatches warning emails via Gmail SMTP, and returns summary JSON.
 */
app.post("/api/attendance/notify-defaulters", async (req, res) => {
    try {
        const { year, month } = req.body || {};

        // PostgreSQL Query: Monthly attendance percentage per student for each subject (< 75%)
        const defaultersQuery = `
            SELECT 
                s.id AS student_id,
                s.roll_no,
                s.student_name,
                COALESCE(s.email, CONCAT('student', s.roll_no, '@college.edu')) AS recipient_email,
                s.parent_name,
                sub.id AS subject_id,
                sub.subject_name,
                COUNT(a.id) AS total_lectures,
                COUNT(CASE WHEN a.status = 'Present' THEN 1 END) AS attended_lectures,
                ROUND(
                    (COUNT(CASE WHEN a.status = 'Present' THEN 1 END)::numeric / NULLIF(COUNT(a.id), 0)::numeric) * 100.0, 
                    2
                ) AS attendance_percentage
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            JOIN subjects sub ON a.subject_id = sub.id
            WHERE 
                ($1::int IS NULL OR EXTRACT(YEAR FROM a.attendance_date) = $1)
                AND ($2::int IS NULL OR EXTRACT(MONTH FROM a.attendance_date) = $2)
            GROUP BY s.id, s.roll_no, s.student_name, s.email, s.parent_name, sub.id, sub.subject_name
            HAVING 
                ((COUNT(CASE WHEN a.status = 'Present' THEN 1 END)::numeric / NULLIF(COUNT(a.id), 0)::numeric) * 100.0) < 75.0
            ORDER BY attendance_percentage ASC, s.roll_no;
        `;

        const currentYear = year || new Date().getFullYear();
        const currentMonth = month || (new Date().getMonth() + 1);

        const { rows: defaulters } = await pool.query(defaultersQuery, [currentYear, currentMonth]);

        if (!defaulters || defaulters.length === 0) {
            return res.status(200).json({
                success: true,
                message: "No students below 75% attendance found for the selected month.",
                count: 0,
                defaulters: []
            });
        }

        const emailResults = [];

        // Loop through each defaulter and dispatch notification email
        for (const student of defaulters) {
            const emailHtml = `
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; border: 1px solid #e2e8f0; border-radius: 8px; overflow: hidden; background: #ffffff;">
                    <div style="background: #dc2626; color: #ffffff; padding: 20px; text-align: center;">
                        <h2 style="margin: 0; font-size: 22px;">🚨 LOW ATTENDANCE WARNING</h2>
                        <p style="margin: 5px 0 0 0; font-size: 14px; opacity: 0.9;">Official College Attendance Notification</p>
                    </div>
                    
                    <div style="padding: 24px; color: #1e293b;">
                        <p style="font-size: 16px;">Dear <strong>${student.student_name}</strong> (Parent: <strong>${student.parent_name || "Parent/Guardian"}</strong>),</p>
                        
                        <p style="line-height: 1.5; color: #475569;">
                            This is an automated attendance alert for <strong>${new Date(currentYear, currentMonth - 1).toLocaleString('default', { month: 'long', year: 'numeric' })}</strong>. 
                            Your current attendance in <strong>${student.subject_name}</strong> has fallen below the mandatory <strong>75%</strong> threshold.
                        </p>
                        
                        <div style="background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 16px; margin: 20px 0;">
                            <table style="width: 100%; border-collapse: collapse; font-size: 14px;">
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b;">Roll Number:</td>
                                    <td style="padding: 8px 0; font-weight: bold; text-align: right;">${student.roll_no}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b;">Subject:</td>
                                    <td style="padding: 8px 0; font-weight: bold; text-align: right;">${student.subject_name}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b;">Total Lectures Conducted:</td>
                                    <td style="padding: 8px 0; font-weight: bold; text-align: right;">${student.total_lectures}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px 0; color: #64748b;">Lectures Attended:</td>
                                    <td style="padding: 8px 0; font-weight: bold; text-align: right;">${student.attended_lectures}</td>
                                </tr>
                                <tr style="border-top: 2px solid #e2e8f0;">
                                    <td style="padding: 10px 0 4px 0; color: #dc2626; font-weight: bold; font-size: 16px;">Current Attendance:</td>
                                    <td style="padding: 10px 0 4px 0; font-weight: bold; font-size: 18px; color: #dc2626; text-align: right;">${student.attendance_percentage}%</td>
                                </tr>
                            </table>
                        </div>

                        <div style="background: #fef2f2; border-left: 4px solid #ef4444; padding: 12px; margin-bottom: 20px;">
                            <p style="margin: 0; color: #991b1b; font-size: 13px; line-height: 1.4;">
                                ⚠️ <strong>Action Required:</strong> A minimum of 75% attendance is required to be eligible for university semester examinations. Please ensure regular attendance in upcoming sessions to bridge this deficit.
                            </p>
                        </div>

                        <p style="font-size: 13px; color: #64748b; margin-top: 24px;">
                            If you believe there is an error or have valid medical documentation, please contact the Head of Department immediately.
                        </p>
                    </div>

                    <div style="background: #f1f5f9; padding: 12px 24px; font-size: 12px; color: #94a3b8; text-align: center;">
                        This is an automated system email from the Attendance Monitoring Cell. Please do not reply directly.
                    </div>
                </div>
            `;

            const mailOptions = {
                from: `"Attendance Department" <${process.env.GMAIL_USER || "noreply.attendance@college.edu"}>`,
                to: student.recipient_email,
                subject: `🚨 Urgent: Low Attendance Warning for ${student.subject_name} (${student.attendance_percentage}%)`,
                html: emailHtml,
            };

            try {
                // If Gmail credentials are configured, dispatch real email
                if (process.env.GMAIL_USER && process.env.GMAIL_APP_PASSWORD) {
                    await transporter.sendMail(mailOptions);
                    emailResults.push({
                        student_id: student.student_id,
                        roll_no: student.roll_no,
                        student_name: student.student_name,
                        subject_name: student.subject_name,
                        percentage: student.attendance_percentage,
                        email: student.recipient_email,
                        status: "sent"
                    });
                } else {
                    // Simulation mode when Gmail credentials are not in .env yet
                    emailResults.push({
                        student_id: student.student_id,
                        roll_no: student.roll_no,
                        student_name: student.student_name,
                        subject_name: student.subject_name,
                        percentage: student.attendance_percentage,
                        email: student.recipient_email,
                        status: "prepared (SMTP credentials required in .env)"
                    });
                }
            } catch (mailErr) {
                console.error(`Failed to send email to ${student.recipient_email}:`, mailErr.message);
                emailResults.push({
                    student_id: student.student_id,
                    roll_no: student.roll_no,
                    student_name: student.student_name,
                    subject_name: student.subject_name,
                    percentage: student.attendance_percentage,
                    email: student.recipient_email,
                    status: "failed",
                    error: mailErr.message
                });
            }
        }

        return res.status(200).json({
            success: true,
            message: `Processed ${emailResults.length} low attendance warnings (< 75%).`,
            count: emailResults.length,
            defaulters: emailResults
        });

    } catch (error) {
        console.error("Error in notify-defaulters endpoint:", error);
        return res.status(500).json({
            success: false,
            message: "Internal server error processing defaulter notifications.",
            error: error.message
        });
    }
});

const PORT = process.env.PORT || 5001;
app.listen(PORT, () => {
    console.log(`Node.js Backend Server running at http://localhost:${PORT}`);
});

module.exports = app;