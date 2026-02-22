import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatNativeDateModule } from '@angular/material/core';
import { MatCardModule } from '@angular/material/card';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { SearchService, TranscriptSearchRequest, SearchHit, JiraTicketSearchRequest, JiraTicketSearchHit } from './search.service';
import { HttpClient } from '@angular/common/http';
import { trigger, transition, style, animate, query, stagger } from '@angular/animations';

@Component({
  selector: 'app-search',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    RouterLink,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
    MatDatepickerModule,
    MatNativeDateModule,
    MatCardModule,
    MatButtonModule,
    MatIconModule,
    MatChipsModule,
    MatProgressSpinnerModule,
    MatButtonToggleModule
  ],
  templateUrl: './search.component.html',
  styleUrls: ['./search.component.scss'],
  animations: [
    trigger('fadeIn', [
      transition(':enter', [
        style({ opacity: 0 }),
        animate('0.5s ease-out', style({ opacity: 1 }))
      ])
    ]),
    trigger('fadeInUp', [
      transition(':enter', [
        style({ opacity: 0, transform: 'translateY(30px)' }),
        animate('0.5s ease-out', style({ opacity: 1, transform: 'translateY(0)' }))
      ])
    ]),
    trigger('fadeInDown', [
      transition(':enter', [
        style({ opacity: 0, transform: 'translateY(-20px)' }),
        animate('0.5s ease-out', style({ opacity: 1, transform: 'translateY(0)' }))
      ])
    ]),
    trigger('slideDown', [
      transition(':enter', [
        style({ height: 0, opacity: 0, overflow: 'hidden' }),
        animate('0.4s ease-out', style({ height: '*', opacity: 1 }))
      ]),
      transition(':leave', [
        animate('0.3s ease-in', style({ height: 0, opacity: 0, overflow: 'hidden' }))
      ])
    ]),
    trigger('pulse', [
      transition('* => *', [
        animate('0.3s ease-in-out', style({ transform: 'scale(1.05)' })),
        animate('0.3s ease-in-out', style({ transform: 'scale(1)' }))
      ])
    ])
  ]
})
export class SearchComponent {
  // Search type
  searchType: 'transcripts' | 'tickets' | 'both' = 'transcripts';

  // Search mode
  searchMode: 'semantic' | 'hybrid' = 'semantic';

  // Search form fields
  query = '';
  transIds: string[] = [];
  ticketIds: string[] = [];
  dateFrom: Date | null = null;
  dateTo: Date | null = null;
  size = 10;

  // Input fields for adding IDs
  transIdInput = '';
  ticketIdInput = '';

  // UI state
  showAdvanced = false;

  // Results
  searchResults: SearchHit[] = [];
  ticketResults: JiraTicketSearchHit[] = [];
  totalResults = 0;
  searchQuery = '';
  isLoading = false;
  hasSearched = false;

  constructor(
    private searchService: SearchService,
    private http: HttpClient
  ) { }

  onSearchTypeChange() {
    console.log('Search type changed to:', this.searchType);
    // Clear previous results when switching types
    this.searchResults = [];
    this.ticketResults = [];
    this.hasSearched = false;
  }

  addTransId() {
    if (this.transIdInput.trim() && !this.transIds.includes(this.transIdInput.trim())) {
      this.transIds.push(this.transIdInput.trim());
      this.transIdInput = '';
    }
  }

  removeTransId(id: string) {
    this.transIds = this.transIds.filter(t => t !== id);
  }

  addTicketId() {
    if (this.ticketIdInput.trim() && !this.ticketIds.includes(this.ticketIdInput.trim())) {
      this.ticketIds.push(this.ticketIdInput.trim());
      this.ticketIdInput = '';
    }
  }

  removeTicketId(id: string) {
    this.ticketIds = this.ticketIds.filter(t => t !== id);
  }

  hasFilters(): boolean {
    return this.transIdInput.trim() !== '' ||
      this.ticketIdInput.trim() !== '' ||
      this.dateFrom !== null ||
      this.dateTo !== null ||
      this.size !== 10;
  }

  search() {
    this.isLoading = true;
    this.hasSearched = true;
    this.searchResults = [];
    this.ticketResults = [];

    if (this.searchType === 'transcripts' || this.searchType === 'both') {
      this.searchTranscripts();
    }

    if (this.searchType === 'tickets' || this.searchType === 'both') {
      this.searchTickets();
    }
  }

  searchTranscripts() {
    // Parse comma-separated IDs
    const transIds = this.transIdInput.trim()
      ? this.transIdInput.split(',').map(id => id.trim()).filter(id => id)
      : [];
    const ticketIds = this.ticketIdInput.trim()
      ? this.ticketIdInput.split(',').map(id => id.trim()).filter(id => id)
      : [];

    const request: TranscriptSearchRequest = {
      query: this.query || undefined,
      transIds: transIds.length > 0 ? transIds : undefined,
      ticketIds: ticketIds.length > 0 ? ticketIds : undefined,
      dateFrom: this.dateFrom ? this.formatDate(this.dateFrom) : undefined,
      dateTo: this.dateTo ? this.formatDate(this.dateTo) : undefined,
      size: this.size,
      useHybrid: this.searchMode === 'hybrid'
    };

    console.log('Searching transcripts with request:', request);

    this.searchService.searchTranscripts(request).subscribe({
      next: (response) => {
        console.log('Search response received:', response);
        this.searchResults = response.hits;
        this.totalResults = response.total;
        this.searchQuery = response.query;
        this.isLoading = false;
      },
      error: (err) => {
        console.error('Error searching transcripts:', err);
        this.isLoading = false;
      },
      complete: () => {
        console.log('Search complete');
        this.isLoading = false;
      }
    });
  }

  searchTickets() {
    // Parse comma-separated ticket IDs if provided
    const ticketIds = this.ticketIdInput.trim()
      ? this.ticketIdInput.split(',').map(id => id.trim()).filter(id => id)
      : [];

    const request: JiraTicketSearchRequest = {
      query: this.query || undefined,
      ticketIds: ticketIds.length > 0 ? ticketIds : undefined,
      size: this.size
    };

    console.log('Searching JIRA tickets with request:', request);

    this.searchService.searchJiraTickets(request).subscribe({
      next: (response) => {
        console.log('JIRA ticket search response:', response);
        this.ticketResults = response.hits;
        
        if (this.searchType === 'tickets') {
          this.totalResults = response.total;
          this.isLoading = false;
        }
      },
      error: (err) => {
        console.error('Error searching JIRA tickets:', err);
        this.ticketResults = [];
        if (this.searchType === 'tickets') {
          this.isLoading = false;
        }
      }
    });
  }

  oldSearch() {
    this.isLoading = true;
    this.hasSearched = true;

    const request: TranscriptSearchRequest = {
      query: this.query || undefined,
      transIds: this.transIds.length > 0 ? this.transIds : undefined,
      ticketIds: this.ticketIds.length > 0 ? this.ticketIds : undefined,
      dateFrom: this.dateFrom ? this.formatDate(this.dateFrom) : undefined,
      dateTo: this.dateTo ? this.formatDate(this.dateTo) : undefined,
      size: this.size
    };

    this.searchService.searchTranscripts(request).subscribe({
      next: (response) => {
        this.searchResults = response.hits;
        this.totalResults = response.total;
        this.searchQuery = response.query;
        this.isLoading = false;
      },
      error: (err) => {
        console.error('Search error:', err);
        this.searchResults = [];
        this.totalResults = 0;
        this.isLoading = false;
      }
    });
  }

  clearFilters() {
    this.query = '';
    this.transIds = [];
    this.ticketIds = [];
    this.transIdInput = '';
    this.ticketIdInput = '';
    this.dateFrom = null;
    this.dateTo = null;
    this.size = 10;
    this.searchResults = [];
    this.ticketResults = [];
    this.totalResults = 0;
    this.hasSearched = false;
  }

  highlightText(text: string): string {
    if (!this.query || !text) {
      return text;
    }

    // Simple highlighting - wrap query matches in <mark> tags
    const regex = new RegExp(`(${this.escapeRegex(this.query)})`, 'gi');
    return text.replace(regex, '<mark>$1</mark>');
  }

  private escapeRegex(str: string): string {
    return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  private formatDate(date: Date): string {
    return date.toISOString().split('T')[0];
  }

  isSearchDisabled(): boolean {
    return !this.query && this.transIds.length === 0 && this.ticketIds.length === 0 && !this.dateFrom && !this.dateTo;
  }

  toggleAdvanced() {
    this.showAdvanced = !this.showAdvanced;
  }

  isSearchModeDisabled(): boolean {
    // Disable semantic/hybrid toggle when searching only tickets
    return this.searchType === 'tickets';
  }
}
