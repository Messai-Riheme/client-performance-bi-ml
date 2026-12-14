<?php

namespace App\Controller;

use App\Service\PredictionApiClient;
use App\Service\PredictionApiException;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;

class PredictionController extends AbstractController
{
    #[Route('/prediction', name: 'app_prediction', methods: ['GET'])]
    public function index(): Response
    {
        return $this->render('prediction/index.html.twig', ['errors' => [], 'values' => []]);
    }

    #[Route('/predict', name: 'app_predict', methods: ['POST'])]
    public function predict(Request $request, PredictionApiClient $api): Response
    {
        if (!$this->isCsrfTokenValid('predict', (string) $request->request->get('_token'))) {
            throw $this->createAccessDeniedException('Jeton CSRF invalide.');
        }

        $values = [
            'CA_TND' => trim((string) $request->request->get('CA_TND', '')),
            'Recouvrement_EUR' => trim((string) $request->request->get('Recouvrement_EUR', '')),
        ];
        $errors = [];
        $numbers = [];
        foreach ($values as $field => $raw) {
            $normalized = str_replace([' ', ','], ['', '.'], $raw);
            if ('' === $normalized || !is_numeric($normalized) || (float) $normalized < 0) {
                $errors[$field] = 'Saisissez un montant positif (ex. 85000 ou 85 000,50).';
            } else {
                $numbers[$field] = (float) $normalized;
            }
        }
        if ($errors) {
            return $this->render('prediction/index.html.twig', ['errors' => $errors, 'values' => $values],
                new Response(null, Response::HTTP_UNPROCESSABLE_ENTITY));
        }

        try {
            $result = $api->predict($numbers['CA_TND'], $numbers['Recouvrement_EUR']);
        } catch (PredictionApiException $e) {
            return $this->render('prediction/index.html.twig', ['errors' => ['api' => $e->getMessage()], 'values' => $values],
                new Response(null, Response::HTTP_SERVICE_UNAVAILABLE));
        }

        return $this->render('prediction/result.html.twig', ['result' => $result, 'inputs' => $numbers]);
    }
}
