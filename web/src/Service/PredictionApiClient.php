<?php

namespace App\Service;

use Psr\Log\LoggerInterface;
use Symfony\Contracts\HttpClient\Exception\ExceptionInterface;
use Symfony\Contracts\HttpClient\HttpClientInterface;

/**
 * HTTP client of the Python prediction API (clientperf.api).
 *
 * Replaces the raw cURL call of the first version: the URL comes from the
 * PREDICTION_API_URL environment variable, a timeout is applied and every
 * failure is converted into a PredictionApiException with a readable message.
 */
class PredictionApiClient
{
    public function __construct(
        private readonly HttpClientInterface $httpClient,
        private readonly LoggerInterface $logger,
        private readonly string $baseUrl,
        private readonly float $timeout = 5.0,
    ) {
    }

    /**
     * @return array{prediction:int,label:string,probability:?float,rule_prediction:int,thresholds:array<string,float>}
     */
    public function predict(float $caTnd, float $recouvrementEur): array
    {
        try {
            $response = $this->httpClient->request('POST', rtrim($this->baseUrl, '/').'/predict', [
                'json' => ['CA_TND' => $caTnd, 'Recouvrement_€' => $recouvrementEur],
                'timeout' => $this->timeout,
            ]);
            $status = $response->getStatusCode();
            $data = $response->toArray(false);
        } catch (ExceptionInterface $e) {
            $this->logger->error('Prediction API unreachable', ['exception' => $e]);
            throw new PredictionApiException('Le service de prédiction est indisponible. Réessayez plus tard.', 0, $e);
        }

        if (200 !== $status) {
            $this->logger->warning('Prediction API error', ['status' => $status, 'body' => $data]);
            throw new PredictionApiException($data['error'] ?? sprintf('Erreur du service de prédiction (HTTP %d).', $status));
        }
        if (!isset($data['prediction'], $data['label'])) {
            throw new PredictionApiException('Réponse inattendue du service de prédiction.');
        }

        return $data;
    }

    public function isHealthy(): bool
    {
        try {
            return 200 === $this->httpClient
                ->request('GET', rtrim($this->baseUrl, '/').'/health', ['timeout' => $this->timeout])
                ->getStatusCode();
        } catch (ExceptionInterface) {
            return false;
        }
    }
}
