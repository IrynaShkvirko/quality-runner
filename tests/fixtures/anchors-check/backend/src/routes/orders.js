const express = require('express');
const router = express.Router();
const pool = require('../db');

router.get('/orders', async (req, res) => res.json([]));
router.post('/orders', async (req, res) => {
  await pool.query('INSERT INTO orders (id, org_id) VALUES ($1, $2)', []);
  res.status(201).end();
});
router.delete('/orders/:id', async (req, res) => res.status(204).end());
